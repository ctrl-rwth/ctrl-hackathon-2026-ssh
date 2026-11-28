"""Review a shared bed pose from pose-tagged wrist views of paved and exposed rim sections."""
import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vlad/bed_localization'))
import bed_from_video as bed
import bed_from_arm as wrist


class Lens:
    def __init__(self, filename):
        self.k, self.d = bed.load_lens(filename)

    def rays(self, pixels):
        return cv2.fisheye.undistortPoints(np.ascontiguousarray(pixels, dtype=float).reshape(-1, 1, 2),
                                           self.k, self.d)[:, 0]

    def pixels(self, rays):
        return cv2.fisheye.distortPoints(np.ascontiguousarray(rays, dtype=float).reshape(-1, 1, 2),
                                         self.k, self.d)[:, 0]


def normal_samples(lens, a, b, mask, center):
    # Camera distortion curves the physical edge. Search normal to that curve,
    # from the bed interior toward the purple lip. Ignore occlusions and isolated pixels.
    t = np.linspace(.025, .975, 160)
    pred = lens.pixels(a + t[:, None]*(b-a))
    tangent = np.gradient(pred, axis=0)
    normal = np.stack([-tangent[:, 1], tangent[:, 0]], axis=1)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    if np.dot(normal.mean(axis=0), center-pred.mean(axis=0)) < 0:
        normal *= -1
    offsets = np.arange(-15, 16)  # mm are estimated later; this search is in image pixels
    xy = np.rint(pred[:, None, :] + offsets[None, :, None]*normal[:, None, :]).astype(int)
    h, w = mask.shape
    ok = (xy[:,:,0]>=0)&(xy[:,:,0]<w)&(xy[:,:,1]>=0)&(xy[:,:,1]<h)
    samples = (mask[xy[:,:,1].clip(0,h-1),xy[:,:,0].clip(0,w-1)]>0)&ok
    hits, indices = [], []
    for j, row in enumerate(samples):
        # Three purple pixels outside, four non-purple pixels immediately inside.
        candidates = [i for i in range(2,len(row)-4) if row[i-2:i+1].all() and not row[i+1:i+5].any()]
        if candidates:
            i=min(candidates,key=lambda i:abs(offsets[i]+.5))
            hits.append(pred[j]+(offsets[i]+.5)*normal[j])
            indices.append(j)
    return np.asarray(hits), np.asarray(indices), t, pred, normal


SIDE = bed.SIDE
SQUARE = np.array([[0.,0.], [SIDE,0.], [SIDE,SIDE], [0.,SIDE]])


class View:
    def __init__(self, root, desc, lens):
        shot = root / desc['shot']
        meta = json.loads((shot/'meta.json').read_text())
        if meta['camera_error'] or meta['moved_during_shot_mm'] is None or meta['moved_during_shot_mm'] > 1:
            raise ValueError(f'Invalid camera or pose capture at {shot}')
        before, after = [meta[k]['pose'] for k in ('robot_before', 'robot_after')]
        if abs(np.dot(before['q'], after['q'])) < np.cos(np.radians(.5)):
            raise ValueError(f'Wrist rotated during exposure at {shot}')
        self.r, self.camera, _, _ = wrist.camera_in_base([before[k] for k in 'xyz'], before['q'])
        self.image = cv2.imread(str(shot/'port0_O3R222_rgb.jpg'))
        self.name = shot.name
        self.desc = desc
        self.lens = lens
        self.hidden = np.zeros(self.image.shape[:2], np.uint8)
        if desc.get('occluders'):
            for poly in json.loads((root/desc['occluders']).read_text()):
                cv2.fillPoly(self.hidden, [np.int32(poly)], 255)
        hsv = cv2.cvtColor(self.image, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (120,54,35), (165,255,255))
        self.sections = []
        for side, surface, *ends in desc['segments']:
            a,b = lens.rays(np.array(ends).reshape(2,2))
            hits, _, _, _, _ = normal_samples(lens,a,b,mask,np.asarray(desc['interior']))
            if len(hits) < 12:
                continue
            u,v = np.rint(hits).astype(int).T
            inside = self.hidden[v,u] == 0
            if inside.sum() < 12:
                continue
            hits = hits[inside][::3]
            self.sections.append((side, surface, hits, lens.rays(hits)))
        if len(self.sections) < 2:
            raise ValueError(f'Insufficient visible edge sections at {shot}')

    def camera_points(self, xy, height, model):
        origin = model[:3]
        axes = Rotation.from_euler('ZYX',model[3:6],degrees=True).as_matrix()
        xyz = np.column_stack([xy,np.full(len(xy),height)])
        return (xyz@axes.T + origin - self.camera) @ self.r

    def pixels(self, xy, height, model):
        c = self.camera_points(xy,height,model)
        return self.lens.pixels(c[:,:2]/c[:,2,None])

    def distances(self, model, angular=False):
        groups = []
        for side,surface,observed,rays in self.sections:
            height = 0 if surface=='top' else -model[6]
            ends = self.camera_points(SQUARE[[side,(side+1)%4]],height,model)
            # All rays to a straight 3D edge lie in a plane through the optical centre.
            line = np.cross(ends[0],ends[1])
            line /= np.linalg.norm(line[:2])
            signed = rays@line[:2]+line[2]
            if angular:
                angular_distance = signed / (np.linalg.norm(line)*np.sqrt(1+(rays*rays).sum(axis=1)))
                groups.append(self.lens.k[0,0]*np.arcsin(np.clip(angular_distance,-1,1)))
                continue
            nearest = self.lens.pixels(rays-signed[:,None]*line[:2])
            groups.append(np.sign(signed)*np.linalg.norm(nearest-observed,axis=1))
        return groups


def fit(views, start, fixed_drop=None):
    def residual(x):
        model = np.r_[x,fixed_drop] if fixed_drop is not None else x
        return np.concatenate([dist*np.sqrt(30/len(dist)) for v in views for dist in v.distances(model,angular=True)])
    # Limits apply to fitting an approximately horizontal physical bed, never to motion.
    lo = [-5000,-5000,-800,-720,-15,-15,0]
    hi = [5000,5000,200,720,15,15,130]
    n = 6 if fixed_drop is not None else 7
    r = least_squares(residual,start[:n],bounds=(lo[:n],hi[:n]),loss='soft_l1',
                      f_scale=2,x_scale=[100,100,50,3,3,3,15][:n],max_nfev=500,ftol=1e-7)
    if not r.success:
        raise ValueError(r.message)
    return np.r_[r.x,fixed_drop] if n==6 else r.x


def stats(view, model):
    result = {}
    for surface in ('top','sand'):
        groups = [g for section,g in zip(view.sections,view.distances(model)) if section[1]==surface]
        if groups:
            err = abs(np.concatenate(groups))
            result[surface] = dict(samples=len(err),median_px=round(float(np.median(err)),2),
                                   p90_px=round(float(np.percentile(err,90)),2))
    return result


def render(view, model, out):
    out.mkdir(parents=True,exist_ok=True)
    plan = view.image.copy()
    for poly,laid in bed.plan_polys(bed.PLAN):
        xy = bed.densify(poly,0,n=10)[:,:2]
        pts = np.rint(view.pixels(xy,0,model)).astype(np.int32)
        cv2.polylines(plan,[pts],True,(161,156,131) if laid else (58,165,52),1,cv2.LINE_AA)
    plan = cv2.addWeighted(plan,.78,view.image,.22,0)
    boundary = view.image.copy()
    for side in range(4):
        t = np.linspace(0,1,700)
        xy = SQUARE[side]+t[:,None]*(SQUARE[(side+1)%4]-SQUARE[side])
        top = np.int32(np.rint(view.pixels(xy,0,model)))
        lower = np.int32(np.rint(view.pixels(xy,-model[6],model)))
        exposed = np.zeros(len(t),bool)
        for idx,begin,end in view.desc['sand_intervals']:
            if idx==side:
                exposed |= (t>=begin)&(t<=end)
        for im in (boundary,plan):
            cv2.polylines(im,[top],False,(30,65,245),2,cv2.LINE_AA)
            for j in range(len(t)-1):
                if exposed[j] and j%16<10:
                    cv2.line(im,tuple(lower[j]),tuple(lower[j+1]),(240,205,30),2,cv2.LINE_AA)
    for label,im in [('boundary',boundary),('plan',plan)]:
        im[view.hidden!=0] = view.image[view.hidden!=0]
        cv2.imwrite(str(out/(label+'.jpg')),im)


def features(view, detector):
    keys, descriptors = detector.detectAndCompute(cv2.cvtColor(view.image, cv2.COLOR_BGR2GRAY), None)
    return np.array([k.pt for k in keys]), descriptors


def reference_landmarks(view, model, pixels):
    # Keep features away from changes of height. In particular, edge pixels and the
    # manually marked rim used for scoring are excluded from feature registration.
    def fill(mask, poly, height):
        pts=view.pixels(bed.densify(poly,height,n=12)[:,:2],height,model)
        cv2.fillPoly(mask,[np.rint(pts).astype(np.int32)],255)
    sand=np.zeros(view.hidden.shape,np.uint8)
    fill(sand,SQUARE,-model[6])
    stones=np.zeros_like(sand)
    for poly,laid in bed.plan_polys(bed.PLAN):
        if laid:
            fill(stones,poly,0)
    # The individual pavers form one continuous paved region.
    stones=cv2.morphologyEx(stones,cv2.MORPH_CLOSE,np.ones((7,7),np.uint8))
    sand[cv2.dilate(stones,np.ones((23,23),np.uint8))!=0]=0
    top=cv2.erode(stones,np.ones((11,11),np.uint8))
    sand=cv2.erode(sand,np.ones((17,17),np.uint8))
    top[view.hidden!=0]=0
    sand[view.hidden!=0]=0
    u,v=np.rint(pixels).astype(int).T
    u=np.clip(u,0,top.shape[1]-1);v=np.clip(v,0,top.shape[0]-1)
    keep=(top[v,u]!=0)|(sand[v,u]!=0)
    z=np.where(top[v,u]!=0,0.,-model[6])
    axes=Rotation.from_euler('ZYX',model[3:6],degrees=True).as_matrix()
    camera=(view.camera-model[:3])@axes
    rays=np.c_[view.lens.rays(pixels),np.ones(len(pixels))]@view.r.T@axes
    distance=(z-camera[2])/rays[:,2]
    xyz=camera+rays*distance[:,None]
    return xyz,keep & (distance>0)


def register_image(view, references, drop):
    detector=cv2.SIFT_create(nfeatures=6500,contrastThreshold=.024)
    pixels, descriptors=features(view,detector)
    matches={}
    for ref, model in references:
        key,desc=features(ref,detector)
        xyz,keep=reference_landmarks(ref,model,key)
        idx=np.flatnonzero(keep)
        if len(idx)<2 or descriptors is None or len(descriptors)<2:
            continue
        for pair in cv2.BFMatcher().knnMatch(desc[idx],descriptors,k=2):
            if len(pair)!=2:
                continue
            a,b=pair
            ratio=a.distance/max(b.distance,1e-8)
            if ratio<.72 and (a.trainIdx not in matches or ratio<matches[a.trainIdx][0]):
                matches[a.trainIdx]=(ratio,xyz[idx[a.queryIdx]])
    if len(matches)<12:
        raise ValueError('Not enough scene features matched across views')
    obj=np.array([v[1] for v in matches.values()])
    image_pixels=pixels[list(matches)]
    rays=view.lens.rays(image_pixels)
    cv2.setRNGSeed(71233)
    ok,rv,tv,idx=cv2.solvePnPRansac(obj,rays,np.eye(3),None,iterationsCount=2500,
                                   reprojectionError=4./view.lens.k[0,0],confidence=.999,
                                   flags=cv2.SOLVEPNP_EPNP)
    if not ok or idx is None or len(idx)<12:
        raise ValueError('No supported camera pose from feature matches')
    idx=idx.ravel()
    if np.any(np.ptp(image_pixels[idx],axis=0)<100):
        raise ValueError('Pose inliers are too concentrated in the image')
    rv,tv=cv2.solvePnPRefineLM(obj[idx],rays[idx],np.eye(3),None,rv,tv)
    axes=view.r@cv2.Rodrigues(rv)[0]
    origin=view.camera+view.r@tv.ravel()
    model=np.r_[origin,Rotation.from_matrix(axes).as_euler('ZYX',degrees=True),drop]
    return model,dict(matches=len(matches),inliers=len(idx),
                      reference_images=[ref.name for ref,_ in references])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('annotations',type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    d=json.loads(args.annotations.read_text())
    views=[View(args.annotations.parent,k,Lens(bed.HANDEYE)) for k in d['views']]
    held=views[d['held_out']]
    training=[v for v in views if v is not held]
    start=np.array([*d['initial_origin'],d['initial_yaw_deg'],0.,0.,-bed.SAND_Z])
    model=fit(training,start)
    result=dict(train_views=[v.name for v in training],held_out=held.name,model_xyz_yaw_pitch_roll_drop=model.tolist(),
                model_scope='Experimental common bed pose in ABB base; no independent physical reference.',views={})
    references=[]
    for v in views:
        global_stats=stats(v,model)
        render(v,model,args.out/v.name/'shared')
        # This diagnostic display can adapt to a single image. Its error is in-sample.
        local=fit([v],model,fixed_drop=model[6]) if len(set(s[0] for s in v.sections))>=3 else None
        info=dict(shared_px=global_stats)
        if local is not None:
            render(v,local,args.out/v.name/'image-review')
            info.update(image_review_px=stats(v,local),image_review_model=local.tolist())
            if v is not held:
                references.append((v,local))
        result['views'][v.name]=info
    if references:
        # Register the partial training view before testing the untouched final image.
        for v in [v for v in training if all(v is not ref for ref,_ in references)]+[held]:
            try:
                estimate,info=register_image(v,references,model[6])
            except ValueError as exc:
                result['views'][v.name]['feature_rejection']=str(exc)
                continue
            render(v,estimate,args.out/v.name/'feature-transfer')
            info.update(edge_error_px=stats(v,estimate),review_model=estimate.tolist())
            result['views'][v.name]['feature_transfer']=info
            if v is not held:
                references.append((v,estimate))
    (args.out/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=1))


if __name__=='__main__':
    main()

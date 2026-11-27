# Challenge: Robotic paving

> Build a mobile robot that lays a paved area stone by stone, with joints as straight as a pro's.

| | |
|---|---|
| **Partner** | Schlun Bau |
| **Area** | Mobile robotics & assembly |
| **Teams** | Up to 3 teams of 3–5 people |

## Why it matters

Laying pavers still means hours of kneeling and lifting heavy stones. The work is tough, skilled
workers are scarce across the industry, and joints and patterns still have to be exact.

## Mission

Let a **cobot arm on a mobile rover** lay a small test area from a **digital laying plan**.

One way to do it:
1. Localise the rover
2. Pick each stone from the pallet
3. Correct its position with a camera

Or surprise us.

## Deliverables

- [ ] A small test area laid by the robot
- [ ] From digital laying plan to laid pattern
- [ ] Check of joints and alignment

**Standard package:**
- [ ] 5-min pitch with live demo
- [ ] Demo video
- [ ] Repo + README
- [ ] One-pager
- [ ] Recorded data as an open dataset (e.g. on Hugging Face)

## Setup and stack

- Mobile rover — **Clearpath Husky A200** (confirmed by organizers, see Q&A)
- Cobot arm with stone gripper — **ABB GoFa CRB 15000** (confirmed by organizers)
- Paving stones and bedding area
- Python · ROS 2 · robot SDK
- Civil engineering or landscaping know-how welcome

## What the jury may look at

| Criterion | What it means for us |
|---|---|
| **Laying accuracy** | Joints and alignment |
| **Degree of autonomy** | How much runs without a human stepping in |
| **Area per time** | How fast the area gets laid |
| **Flexibility of patterns** | Different laying patterns from the plan |

## Special prize

Pitch the solution to Schlun Bau once more and take it further together.

## Organizer Q&A (from the event chat)

1. **Q:** Do we already know which robot we are using, or is it a surprise?
   - **A** (Vinh, CTRL.evOP, 15.11.26): An **ABB GoFa CRB 15000** cobot on a **Clearpath Husky A200**
     rover. They prepare a starter repo for the weekend.
2. **Q** (mGeethik, 16.11.26): Are the sim environments provided, or should we build them ourselves
   during the challenge?
   - **A** (Vinh, CTRL.evOP, 18.11.26): The organizers build the **simulation environments** for us,
     so we don't need to worry about that part. The specific details come in the **challenge
     presentation on Friday**, and they provide a **base repo** we can work on.

### What this means for us

- **Hardware is known:** ABB GoFa CRB 15000 (arm) + Clearpath Husky A200 (rover).
- **Don't build our own simulation** — it will be provided.
- **A base/starter repo is coming.** Don't commit to a code structure before we've seen it;
  we'll integrate with it (or build on top of it) once it's released.
- **Open until Friday's presentation:** sim details, robot SDK/interfaces, stone and pallet
  specs, the laying-plan format.

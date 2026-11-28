#!/usr/bin/env bash
# Digital twin on the laptop screen: RViz + simulated GoFa, with the pick-carry-place demo looping.
cd /home/johankim/paving
rm -f ~/.paving_sim.json
( sleep 15; while true; do rm -f ~/.paving_sim.json; ROBOT_SIM=1 ROBOT_SIM_SPEED=0.5 python3 -s scripts/sim_demo.py; sleep 6; done ) &
ROS_DOMAIN_ID=78 exec /home/johankim/paving/ros/start.sh sim:=true

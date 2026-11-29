# Links

Start with the [current challenge brief](challenge.md) for team decisions, hardware status and submission requirements.

## Official kickoff

- [CTRL hackathon event page and schedule](https://www.ctrl-rwth.de/events/ctrl-hackathon-2026)
- [Official CTRL kickoff repository](https://github.com/ctrl-rwth/ctrl-hackathon-2026/tree/main)
- [Paving the Way kickoff README on GitHub](https://github.com/ctrl-rwth/ctrl-hackathon-2026/blob/main/paving-the-way/README.md)
- [Friday kickoff slides](https://github.com/ctrl-rwth/ctrl-hackathon-2026/blob/main/_Kick-Off-Slides/20261127_Construction%20Robotics%20Hackathon_Friday_KickOff.pdf). PDF pages 17–18 cover submissions and scoring, 29–30 cover lab rules, 51–57 cover Schlun Bau's brief, and 108 covers the simulator.
- [Hugging Face dataset landing page, access request and terms](https://huggingface.co/datasets/ctrl-rwth/hackathon-2026)
- [Paving challenge data folder](https://huggingface.co/datasets/ctrl-rwth/hackathon-2026/tree/main/challenges/paving-the-way) · [Paving dataset README](https://huggingface.co/datasets/ctrl-rwth/hackathon-2026/blob/main/challenges/paving-the-way/README.md). The files require approved dataset access.

## Team dataset

- [ctrl-team-ssh/paving on Hugging Face](https://huggingface.co/datasets/ctrl-team-ssh/paving) is the team's public dataset for large files such as recordings and model weights. It holds the [demo video](https://huggingface.co/datasets/ctrl-team-ssh/paving/blob/main/demo.mp4). [Download and upload commands](../data/README.md#large-files-on-hugging-face)

## Doosan programming and control

The **Doosan M1013** was the alternative arm. Its nameplate lists 1300 mm reach, 33 kg arm mass and 10 kg maximum payload. Doosan's ROS 2 examples use `model:=m1013`. These references are available if the team returns to that setup.

- Model specifications for payload, reach, arm mass and tool I/O. [M1013 user manual](https://manual.doosanrobotics.com/en/user-manual/3.3.0/1-m-h-series/m1013)
- Official driver with support for a virtual controller. [Doosan ROS 2 repository](https://github.com/DoosanRobotics/doosan-robot2) · [Jazzy Python API](https://doosanrobotics.github.io/doosan-robotics-ros-manual/jazzy/python_api.html) · [Humble docs](https://doosanrobotics.github.io/doosan-robotics-ros-manual/humble/)
- Doosan Robot Language and its programming environment. [DRL manual with version selector](https://manual.doosanrobotics.com/en/programming-manual/3.7.0/publish) · [DART-Studio real and virtual program runs](https://manual.doosanrobotics.com/en/dart-studio/3.4.0/publish/run-a-program)
- Doosan's controller library. [DRFL API docs](https://doosanrobotics.github.io/doosan-robotics-api-manual/) · [API-DRFL repository](https://github.com/DoosanRobotics/API-DRFL)

## Simulation and robot references

The kickoff starter kit models the ABB GoFa on the Husky in Gazebo with ROS 2 Humble, MoveIt and RViz. The Doosan arm has separate simulation options.

- [SMAROBIX starter repository](https://github.com/smarobix/ctrl-hackathon-2026-kit) · [Husky–GoFa setup and example](https://github.com/smarobix/ctrl-hackathon-2026-kit/blob/main/husky-gofa/README.md) · [Dockerfile](https://github.com/smarobix/ctrl-hackathon-2026-kit/blob/main/husky-gofa/Dockerfile)
- [ROS 2 Humble installation docs](https://docs.ros.org/en/humble/Installation.html) · [ROS 2 Humble source manifest](https://github.com/ros2/ros2/tree/humble) (for a separate ROS environment or source reference)
- [ROS-Industrial ABB GoFa description](https://github.com/ros-industrial/abb/tree/45f4769d826cf3ac62a65495f2db67b78b0c81df/abb_crb15000_support) (model files fetched by the simulator build)
- [Clearpath Husky A200 manual](https://docs.clearpathrobotics.com/docs_robots/outdoor_robots/husky/a200/user_manual_husky/)

## ABB GoFa programming and API

The current GoFa uses RWS 2.0 and a RAPID module on the controller. Johan verified the connection from Windows/WSL. Use these references for the ABB API and RobotStudio. [Team connection notes](../johan/paving/docs/index.md) · [Mac connection checklist](challenge.md#mac-connection-checklist)

- ABB's desktop environment for RAPID programming and virtual-controller testing. [RobotStudio Desktop](https://www.abb.com/global/en/areas/robotics/products/software/robotstudio-suite/robotstudio-desktop) · [RobotStudio product and downloads](https://one.robotics.abb.com/en/software/p/RobotStudio) · [Get started in 30 minutes](https://www.abb.com/global/en/areas/robotics/products/software/robotstudio-suite/robotstudio-tutorials)
- ABB's controller API. Select the lab's RobotWare version. [Robot Web Services version selector](https://robotwebservices.robotics.abb.com/) · [RWS getting started](https://robotwebservices.robotics.abb.com/introduction?parent=Getting+started) · [RWS 2.0 RAPID API](https://developercenter.robotstudio.com/api/RWS/?urls.primaryName=RAPID+Service)
- ABB's programming language reference for RobotWare 7. [RAPID instruction manual](https://search.abb.com/library/Download.aspx?DocumentID=3HAC065038-001&LanguageCode=en&DocumentPartId=&Action=Launch)
- ABB's native Windows tooling. [RobotStudio SDK](https://developercenter.robotstudio.com/api/robotstudio/) · [PC SDK](https://developercenter.robotstudio.com/api/pcsdk/) · [RobotStudio 2026.4 release notes, MCP server on page 7](https://library.e.abb.com/public/3e24ab77d80f48a781b238b7ed44a1f6/RobotStudio%202026.4%20Release%20Notes.pdf#page=7)
- ABB's example of RAPID using camera-derived targets, and ifm's platform support for our separate camera software. [OmniCore Integrated Vision manual, §5.3.11](https://search.abb.com/library/Download.aspx?DocumentID=3HAC067707-001&LanguageCode=en&DocumentPartId=&Action=Launch) · [ifm3d supported operating systems](https://api.ifm3d.com/html/content/README.html#supported-operating-systems)

See [Current setup](challenge.md#current-setup) for what the lab has confirmed.

## Tools from the kickoff

- Browse ROS packages and tools. [robodev.tools](https://robodev.tools/)
- Inspect live ROS 2 nodes, topics, and QoS in VS Code. [SMAROBIX Insights beta](https://www.smarobix.com/roscon2026)

## Team research

- Design synthesis on precise placement, perception options, joint measurement and the demo. [Web research synthesis](deep-research1.md)
- Evidence review of paving tolerances, prior art, hardware and driver leads, and dataset tooling. [ERC Deep Research report](deep-research2.md)

The reports contain pre-kickoff assumptions, including ABB-specific control options. Use the [research takeaways in the brief](challenge.md#research-takeaways) for how they apply to the current project.

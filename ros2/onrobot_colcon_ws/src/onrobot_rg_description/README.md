# onrobot_rg_description

The `onrobot_rg_description` package installs the meshes and the robot descriptions of the OnRobot RG grippers on ROS 2, from the package of the same name of the Harada Laboratory of Osaka University, which exists for ROS 1 only.
It holds no copy of them: `CMakeLists.txt` reads them from the submodule `onrobot` in `ros1/onrobot_catkin_ws/`, so that one copy serves both versions of ROS, and a robot description finds them under the same name.
The four files of `urdf/` replace the transmissions and the plugins of Gazebo Classic, which ROS 2 does not use, with empty macros.

- Maintainer: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- Author of the meshes and the descriptions: Takuya Kiyokawa.
- License of the meshes and the descriptions: MIT License, as [`NOTICE`](../../../../NOTICE) records.

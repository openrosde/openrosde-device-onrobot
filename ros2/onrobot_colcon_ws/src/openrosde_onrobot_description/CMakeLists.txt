cmake_minimum_required(VERSION 3.10)
project(openrosde_onrobot_description)

find_package(ament_cmake REQUIRED)

# Install the description of the OnRobot Quick Changer of the package of the same name of ROS 1, so that one copy serves both ROS.
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/../../../../ros1/onrobot_catkin_ws/src/openrosde_onrobot_description/urdf
  DESTINATION share/${PROJECT_NAME}
)

# Install the description of 'ros2_control', which exists on ROS 2 only.
install(DIRECTORY urdf
  DESTINATION share/${PROJECT_NAME}
)

ament_package()

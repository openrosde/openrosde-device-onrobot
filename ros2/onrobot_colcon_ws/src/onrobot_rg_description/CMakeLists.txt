cmake_minimum_required(VERSION 3.10)
project(onrobot_rg_description)

find_package(ament_cmake REQUIRED)

# Name the package of the same name in the submodule 'onrobot' of the Catkin workspace, so that one copy serves both ROS.
set(UPSTREAM_PACKAGE_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../../../../ros1/onrobot_catkin_ws/src/onrobot/onrobot_rg_description)
if(NOT EXISTS ${UPSTREAM_PACKAGE_DIR}/urdf/onrobot_rg2_model_macro.xacro)
  message(FATAL_ERROR "The submodule 'onrobot' is empty: run 'bash ./scripts/update-git-submodules.bash' of OpenRoSDE.")
endif()

# Install its meshes and its descriptions, apart from the plugins of Gazebo Classic and the transmissions of ROS 1.
install(DIRECTORY ${UPSTREAM_PACKAGE_DIR}/meshes
  DESTINATION share/${PROJECT_NAME}
)
install(DIRECTORY ${UPSTREAM_PACKAGE_DIR}/urdf
  DESTINATION share/${PROJECT_NAME}
  PATTERN "*_gazebo.xacro" EXCLUDE
  PATTERN "*_transmission.xacro" EXCLUDE
)

# Install the empty macros that take their place, which the descriptions include and call.
install(DIRECTORY urdf
  DESTINATION share/${PROJECT_NAME}
)

ament_package()

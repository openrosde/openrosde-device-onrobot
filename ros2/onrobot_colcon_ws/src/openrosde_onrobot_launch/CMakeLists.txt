cmake_minimum_required(VERSION 3.10)
project(openrosde_onrobot_launch)

find_package(ament_cmake REQUIRED)

# Install the nodes, which the launch files start as executables of the package.
install(PROGRAMS
  scripts/onrobot_rg_driver.py
  scripts/onrobot_rg_gripper_action.py
  scripts/onrobot_rg_joint_states.py
  scripts/onrobot_rg_joy_button.py
  DESTINATION lib/${PROJECT_NAME}
)

# Install the launch files and the settings of the controllers.
install(DIRECTORY config launch
  DESTINATION share/${PROJECT_NAME}
)

ament_package()

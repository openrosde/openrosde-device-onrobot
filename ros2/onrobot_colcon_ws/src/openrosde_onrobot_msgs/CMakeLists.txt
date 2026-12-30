cmake_minimum_required(VERSION 3.10)
project(openrosde_onrobot_msgs)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

# Generate the interfaces.
rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/GripperStatus.msg"
  "srv/SetCommand.srv"
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()

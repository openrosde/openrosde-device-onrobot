#!/bin/bash

# This script checks the OnRobot device inside the container of a setup that activates it, as part of the CI of OpenRoSDE.
# 'ci/run-extension-checks.bash' of OpenRoSDE runs it once the workspaces of the setup are built and sourced, in a container without any network.
# On ROS 1, it resolves every launch file of 'openrosde_onrobot_launch' with 'roslaunch --files' and '--dump-params', which start no node, compiles its Python nodes, and checks what the gripper action makes of each answer of the gripper.
# On ROS 2, it resolves every launch file with 'ros2 launch --print', which starts no node either, then runs the nodes against a simulated OnRobot Compute Box with 'ci/check-ros2-gripper.py', and moves an OnRobot RG2 and an OnRobot RG6 in Gazebo with 'ci/check-ros2-gazebo.py'.
# On both, it renders the OnRobot Quick Changer with 'xacro', then checks it with 'check_urdf' and its links, joints, and origins.
#
# Usage: bash ./ci/check-in-container.bash <robot-setup>
#
# <robot-setup>: The setup whose container runs the check, such as 'ur5e-ros1' or 'ur5e-ros2'.

################################################################################

# Resolve the folder of the checks.
OPENROSDE_ONROBOT_CI_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Remember the checks that fail, so that every check runs before the script fails.
OPENROSDE_ONROBOT_FAILED_CHECKS=""

# Record a failed check by its name.
function openrosde-onrobot-fail-check () {
  echo "Error: $1"
  OPENROSDE_ONROBOT_FAILED_CHECKS="${OPENROSDE_ONROBOT_FAILED_CHECKS}"$'\n'"  - $1"
}

# Find the packages of the device in the sourced workspaces, with the tool of the ROS that they run, whose setup files set 'ROS_VERSION'.
if [ "${ROS_VERSION}" = "2" ]; then
  OPENROSDE_ONROBOT_LAUNCH_DIR="$(ros2 pkg prefix --share openrosde_onrobot_launch)"
  OPENROSDE_ONROBOT_DESCRIPTION_DIR="$(ros2 pkg prefix --share openrosde_onrobot_description)"
else
  OPENROSDE_ONROBOT_LAUNCH_DIR="$(rospack find openrosde_onrobot_launch)"
  OPENROSDE_ONROBOT_DESCRIPTION_DIR="$(rospack find openrosde_onrobot_description)"
fi
if [ -z "${OPENROSDE_ONROBOT_LAUNCH_DIR}" ] || [ -z "${OPENROSDE_ONROBOT_DESCRIPTION_DIR}" ]; then
  echo "Error: The packages 'openrosde_onrobot_launch' and 'openrosde_onrobot_description' are not in the sourced workspaces of the setup '$1'."
  exit 1
fi
echo "Checking the OnRobot device in the setup '$1' on ROS ${ROS_VERSION}."

################################################################################

# Check the launch files and the nodes on ROS 1.
function openrosde-onrobot-check-ros1 () {
  # Resolve every launch file and dump its parameters, which starts no node and needs no ROS master.
  for OPENROSDE_ONROBOT_LAUNCH_FILE in "${OPENROSDE_ONROBOT_LAUNCH_DIR}"/launch/*.launch; do
    if roslaunch --files "${OPENROSDE_ONROBOT_LAUNCH_FILE}" > /dev/null && roslaunch --dump-params "${OPENROSDE_ONROBOT_LAUNCH_FILE}" > /dev/null; then
      echo "Resolved '$(basename "${OPENROSDE_ONROBOT_LAUNCH_FILE}")'."
    else
      openrosde-onrobot-fail-check "'$(basename "${OPENROSDE_ONROBOT_LAUNCH_FILE}")' does not resolve its files or its parameters."
    fi
  done

  # Compile every Python node, into a temporary folder rather than next to the sources.
  OPENROSDE_ONROBOT_PYCACHE_DIR="$(mktemp -d)"
  for OPENROSDE_ONROBOT_SCRIPT_FILE in "${OPENROSDE_ONROBOT_LAUNCH_DIR}"/scripts/*.py; do
    if ! PYTHONPYCACHEPREFIX="${OPENROSDE_ONROBOT_PYCACHE_DIR}" python3 -m py_compile "${OPENROSDE_ONROBOT_SCRIPT_FILE}"; then
      openrosde-onrobot-fail-check "'$(basename "${OPENROSDE_ONROBOT_SCRIPT_FILE}")' does not compile."
    fi
  done
  rm -rf "${OPENROSDE_ONROBOT_PYCACHE_DIR}"

  # Check the result of the gripper action for each answer of the command service, whose fields the real gripper leaves empty, without any node.
  if ! PYTHONDONTWRITEBYTECODE=1 python3 - "${OPENROSDE_ONROBOT_LAUNCH_DIR}/scripts/onrobot_rg_gripper_action.py" <<'EOF'
import importlib.util
import sys
import rospy
from control_msgs.msg import GripperCommandActionGoal
from onrobot_rg_control.srv import SetCommandResponse
rospy.rostime.set_rostime_initialized(True)
spec = importlib.util.spec_from_file_location('onrobot_rg_gripper_action', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class Publisher(object):
    def publish(self, message):
        self.message = message

for answer, is_reached in ((SetCommandResponse(success=None, message=None), True), (SetCommandResponse(success=True, message='Published.'), True), (SetCommandResponse(success=False, message='Unsupported.'), False)):
    action = module.OnrobotRgGripperAction.__new__(module.OnrobotRgGripperAction)
    action.gripper_service_name = '/onrobot_rg/set_command'
    action.gripper_open_command, action.gripper_close_command, action.open_position_threshold = 'o', 'c', 0.05
    action.gripper_service = lambda command: answer
    action.result_publisher, action.status_publisher = Publisher(), Publisher()
    action._handle_goal(GripperCommandActionGoal())
    if action.result_publisher.message.result.reached_goal != is_reached:
        sys.exit("The action answers %s to the answer '%s' of the gripper." % (not is_reached, answer))
EOF
  then
    openrosde-onrobot-fail-check "The gripper action does not follow the answers of the gripper."
  fi
}

# Start the given gripper alone in Gazebo in a process group of its own, move it, stop every node of the launch file by stopping the group, and print the end of its log when the check failed.
function openrosde-onrobot-check-gazebo () {
  local OPENROSDE_ONROBOT_GRIPPER="$1"
  local OPENROSDE_ONROBOT_LOG_FILE OPENROSDE_ONROBOT_LAUNCH_PID OPENROSDE_ONROBOT_WAITED_SECONDS
  OPENROSDE_ONROBOT_LOG_FILE="$(mktemp "/tmp/openrosde-onrobot-${OPENROSDE_ONROBOT_GRIPPER}-XXXXXX.log")"
  setsid ros2 launch "${OPENROSDE_ONROBOT_CI_DIR}/onrobot_rg_gazebo_check.launch.xml" "gripper:=${OPENROSDE_ONROBOT_GRIPPER}" < /dev/null > "${OPENROSDE_ONROBOT_LOG_FILE}" 2>&1 &
  OPENROSDE_ONROBOT_LAUNCH_PID=$!
  if ! timeout 200 python3 "${OPENROSDE_ONROBOT_CI_DIR}/check-ros2-gazebo.py" "${OPENROSDE_ONROBOT_GRIPPER}" 90; then
    openrosde-onrobot-fail-check "The gripper '${OPENROSDE_ONROBOT_GRIPPER}' does not follow its commands in Gazebo. End of its log:"
    tail -n 60 "${OPENROSDE_ONROBOT_LOG_FILE}"
  fi
  kill -INT -- "-${OPENROSDE_ONROBOT_LAUNCH_PID}" > /dev/null 2>&1
  for OPENROSDE_ONROBOT_WAITED_SECONDS in $(seq 1 20); do
    kill -0 -- "-${OPENROSDE_ONROBOT_LAUNCH_PID}" > /dev/null 2>&1 || break
    sleep 1
  done
  kill -KILL -- "-${OPENROSDE_ONROBOT_LAUNCH_PID}" > /dev/null 2>&1
  rm -f "${OPENROSDE_ONROBOT_LOG_FILE}"
}

# Check the launch files and the nodes on ROS 2, whose nodes discover each other on the loopback alone.
function openrosde-onrobot-check-ros2 () {
  local OPENROSDE_ONROBOT_NETWORK_INTERFACE_DIR OPENROSDE_ONROBOT_NETWORK_INTERFACE
  export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
  export ROS_DOMAIN_ID=77
  export PYTHONDONTWRITEBYTECODE=1
  unset ROS_STATIC_PEERS

  for OPENROSDE_ONROBOT_LAUNCH_FILE in "${OPENROSDE_ONROBOT_LAUNCH_DIR}"/launch/*.launch.xml; do
    if ros2 launch --print "${OPENROSDE_ONROBOT_LAUNCH_FILE}" > /dev/null; then
      echo "Resolved '$(basename "${OPENROSDE_ONROBOT_LAUNCH_FILE}")'."
    else
      openrosde-onrobot-fail-check "'$(basename "${OPENROSDE_ONROBOT_LAUNCH_FILE}")' does not resolve."
    fi
  done

  # Check the address of the Compute Box that the launch file of the real gripper takes when the variable is not set, empty, or set, which starts no node.
  if ! python3 - "${OPENROSDE_ONROBOT_LAUNCH_DIR}/launch/onrobot_rg_control_default_realworld.launch.xml" <<'EOF'
import os
import sys
from launch import LaunchContext
from launch.actions import DeclareLaunchArgument, SetLaunchConfiguration
from launch.launch_description_sources import AnyLaunchDescriptionSource
for value, address in ((None, '192.168.1.1'), ('', '192.168.1.1'), ('192.0.2.7', '192.0.2.7')):
    os.environ.pop('OPENROSDE_ONROBOT_COMPUTE_BOX_IP', None)
    if value is not None:
        os.environ['OPENROSDE_ONROBOT_COMPUTE_BOX_IP'] = value
    context = LaunchContext()
    for entity in AnyLaunchDescriptionSource(sys.argv[1]).get_launch_description(context).entities:
        if isinstance(entity, (DeclareLaunchArgument, SetLaunchConfiguration)):
            entity.visit(context)
    if context.launch_configurations['ip'] != address:
        sys.exit("The address is '%s' rather than '%s'." % (context.launch_configurations['ip'], address))
EOF
  then
    openrosde-onrobot-fail-check "The launch file of the real gripper does not find the address of its Compute Box."
  fi

  # Refuse to start any node while a network interface other than the loopback is up, whose flags carry 'IFF_UP' (0x1), so that no command reaches a real gripper.
  for OPENROSDE_ONROBOT_NETWORK_INTERFACE_DIR in /sys/class/net/*; do
    OPENROSDE_ONROBOT_NETWORK_INTERFACE="$(basename "${OPENROSDE_ONROBOT_NETWORK_INTERFACE_DIR}")"
    if [ "${OPENROSDE_ONROBOT_NETWORK_INTERFACE}" = "lo" ] || [ ! -f "${OPENROSDE_ONROBOT_NETWORK_INTERFACE_DIR}/flags" ]; then
      continue
    fi
    if (( $(cat "${OPENROSDE_ONROBOT_NETWORK_INTERFACE_DIR}/flags") & 0x1 )); then
      openrosde-onrobot-fail-check "The network interface '${OPENROSDE_ONROBOT_NETWORK_INTERFACE}' is up, so this check starts no node: run it in a container without network, as the CI does."
      return
    fi
  done

  if ! timeout 120 python3 "${OPENROSDE_ONROBOT_CI_DIR}/check-ros2-gripper.py"; then
    openrosde-onrobot-fail-check "The nodes of the gripper fail against the simulated OnRobot Compute Box."
  fi
  openrosde-onrobot-check-gazebo rg2
  openrosde-onrobot-check-gazebo rg6
}

# Run the checks of the ROS of the setup.
if [ "${ROS_VERSION}" = "2" ]; then
  openrosde-onrobot-check-ros2
else
  openrosde-onrobot-check-ros1
fi

################################################################################

# Render the quick changer alone with the prefix 'qc_', drawn with primitive shapes and with meshes, and check each description.
OPENROSDE_ONROBOT_URDF_DIR="$(mktemp -d)"
OPENROSDE_ONROBOT_QC_XACRO_FILE="${OPENROSDE_ONROBOT_DESCRIPTION_DIR}/urdf/onrobot_quick_changer_qc-r_v3_standalone.xacro"
if xacro "${OPENROSDE_ONROBOT_QC_XACRO_FILE}" prefix:=qc_ > "${OPENROSDE_ONROBOT_URDF_DIR}/primitive.urdf" \
  && xacro "${OPENROSDE_ONROBOT_QC_XACRO_FILE}" prefix:=qc_ visual_mesh:=package://openrosde_onrobot_description/visual.stl collision_mesh:=package://openrosde_onrobot_description/collision.stl > "${OPENROSDE_ONROBOT_URDF_DIR}/mesh.urdf"; then
  for OPENROSDE_ONROBOT_URDF_NAME in primitive mesh; do
    if ! check_urdf "${OPENROSDE_ONROBOT_URDF_DIR}/${OPENROSDE_ONROBOT_URDF_NAME}.urdf" > /dev/null; then
      openrosde-onrobot-fail-check "The quick changer drawn with ${OPENROSDE_ONROBOT_URDF_NAME} geometry fails 'check_urdf'."
    fi
  done
  # Check the links, the joints with their parents, children, and origins, and the geometry of the body, against the description of the SDE.
  if ! python3 - "${OPENROSDE_ONROBOT_URDF_DIR}" <<'PYTHON'
import sys
import xml.etree.ElementTree as ET

expected_links = ['tool0', 'qc_robot_mount', 'qc_body', 'qc_tool_mount']
expected_joints = {
    'qc_robot_mount_joint': ('tool0', 'qc_robot_mount', '0 0 0'),
    'qc_robot_joint': ('qc_robot_mount', 'qc_body', '0 0 0'),
    'qc_tool_joint': ('qc_body', 'qc_tool_mount', '0 0 0.0136'),
}
expected_geometry = {
    'primitive': ['cylinder length=0.0136 radius=0.0355', 'cylinder length=0.0136 radius=0.0355'],
    'mesh': ['mesh filename=package://openrosde_onrobot_description/visual.stl', 'mesh filename=package://openrosde_onrobot_description/collision.stl'],
}
errors = []
for name, geometry in expected_geometry.items():
    robot = ET.parse('%s/%s.urdf' % (sys.argv[1], name)).getroot()
    links = [link.get('name') for link in robot.findall('link')]
    if sorted(links) != sorted(expected_links):
        errors.append('%s: links %s instead of %s' % (name, links, expected_links))
    joints = {}
    for joint in robot.findall('joint'):
        joints[joint.get('name')] = (joint.find('parent').get('link'), joint.find('child').get('link'), joint.find('origin').get('xyz'))
    if joints != expected_joints:
        errors.append('%s: joints %s instead of %s' % (name, joints, expected_joints))
    body = robot.find("link[@name='qc_body']")
    shapes = []
    for part in ('visual', 'collision'):
        shape = body.find(part + '/geometry')[0]
        shapes.append(' '.join([shape.tag] + ['%s=%s' % item for item in sorted(shape.attrib.items())]))
    if shapes != geometry:
        errors.append('%s: geometry %s instead of %s' % (name, shapes, geometry))
for error in errors:
    print('Error: The quick changer, ' + error)
sys.exit(1 if errors else 0)
PYTHON
  then
    openrosde-onrobot-fail-check "The quick changer does not render the links, joints, origins, and geometry of the description of the SDE."
  else
    echo "Rendered the quick changer with 'qc_robot_mount', 'qc_body', and 'qc_tool_mount' and their origins, with primitive shapes and with meshes."
  fi
else
  openrosde-onrobot-fail-check "'onrobot_quick_changer_qc-r_v3_standalone.xacro' does not render with 'xacro'."
fi
rm -rf "${OPENROSDE_ONROBOT_URDF_DIR}"

################################################################################

# Report the result, and fail if any check failed.
if [ -n "${OPENROSDE_ONROBOT_FAILED_CHECKS}" ]; then
  echo "These checks of the OnRobot device failed:${OPENROSDE_ONROBOT_FAILED_CHECKS}"
  exit 1
fi
echo "Every check of the OnRobot device passed."

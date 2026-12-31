# Status of an OnRobot RG2 or RG6 gripper, with every length in 1/10 millimeters, as the OnRobot Compute Box gives it.
# It holds the fields of 'onrobot_rg_control/OnRobotRGInput' of ROS 1, whose names ROS 2 does not allow, and the bits of its status one by one.

# Offset of the fingertips that the OnRobot Compute Box holds (gFOF).
int16 fingertip_offset

# Width between the insides of the aluminum fingers, without the offset of the fingertips (gGWD).
uint16 finger_width

# Width between the fingertips, with their offset (gWDF).
uint16 width

# A motion is ongoing, during which the gripper accepts no new command.
bool busy

# The gripper holds an object, from the inside or from the outside.
bool grip_detected

# The safety switches of the gripper, and the circuits that they trigger, which stop every motion until the power of the gripper restarts.
bool safety_switch_1_pushed
bool safety_circuit_1_triggered
bool safety_switch_2_pushed
bool safety_circuit_2_triggered

# A safety switch was pushed when the power of the gripper came on.
bool safety_error

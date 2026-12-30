#!/usr/bin/env python3

"""Toggle an OnRobot RG gripper with a button of any sensor_msgs/msg/Joy device.

A press of the button, such as Button 1 of a 3Dconnexion SpaceMouse on /spacenav/joy, closes an
open gripper and opens a closed one, through the command service of onrobot_rg_driver.py. The state
comes from the status of the gripper, whatever moved it last, or from the parameter
gripper_initial_state and the presses that followed while no status arrives.
"""

import time

import rclpy
from openrosde_onrobot_msgs.msg import GripperStatus
from openrosde_onrobot_msgs.srv import SetCommand
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Joy

# Width of each gripper when it is open, in 1/10 millimeters.
MAX_WIDTHS = {"rg2": 1100, "rg6": 1600}

# Seconds after which a status is too old to tell the state of the gripper.
STATUS_TIMEOUT = 1.0


class OnrobotRgJoyButton(Node):
    def __init__(self):
        super().__init__("onrobot_rg_joy_button")
        joy_topic = self.declare_parameter("joy_topic", "/joy").value
        self.gripper_button_index = self.declare_parameter("gripper_button_index", 1).value
        gripper_service_name = self.declare_parameter("gripper_service_name", "/onrobot_rg/set_command").value
        self.gripper_open_command = self.declare_parameter("gripper_open_command", "o").value
        self.gripper_close_command = self.declare_parameter("gripper_close_command", "c").value
        self.is_open = self.declare_parameter("gripper_initial_state", "open").value.lower() != "closed"
        self.max_width = MAX_WIDTHS[self.declare_parameter("gripper", "rg2").value]
        status_topic = self.declare_parameter("status_topic", "/OnRobotRGInput").value
        # Seconds after which a command without an answer counts as lost, such as when the driver died during it, more than the driver takes for any motion.
        self.command_timeout = self.declare_parameter("command_timeout", 30.0).value

        self.was_pressed = False
        self.pending_command = None
        self.command_time = 0.0
        self.status = None
        self.status_time = 0.0
        self.gripper_client = self.create_client(SetCommand, gripper_service_name)
        self.status_subscription = self.create_subscription(GripperStatus, status_topic, self._handle_status, 1)
        self.joy_subscription = self.create_subscription(Joy, joy_topic, self._handle_joy, 1)

    def _handle_status(self, status):
        self.status = status
        self.status_time = time.monotonic()

    def _handle_joy(self, joy_message):
        is_pressed = 0 <= self.gripper_button_index < len(joy_message.buttons) and bool(joy_message.buttons[self.gripper_button_index])
        if is_pressed and not self.was_pressed:
            self._toggle_gripper()
        self.was_pressed = is_pressed

    def _toggle_gripper(self):
        # Leave out a press during a motion, whose end tells the next state.
        if self.pending_command is not None and not self.pending_command.done():
            if time.monotonic() - self.command_time < self.command_timeout:
                return
            self.gripper_client.remove_pending_request(self.pending_command)
        if not self.gripper_client.service_is_ready():
            self.get_logger().warning("The service '%s' is not ready." % self.gripper_client.srv_name, throttle_duration_sec=5.0)
            return

        # A gripper that holds an object is closed, whatever the width of the object.
        if self.status is not None and time.monotonic() - self.status_time < STATUS_TIMEOUT:
            self.is_open = not self.status.grip_detected and self.status.width >= self.max_width / 2
        self.pending_command = self.gripper_client.call_async(SetCommand.Request(command=self.gripper_close_command if self.is_open else self.gripper_open_command))
        self.command_time = time.monotonic()
        self.pending_command.add_done_callback(self._handle_response)

    def _handle_response(self, future):
        response = future.result()
        if response is not None and response.success:
            self.is_open = not self.is_open
        elif response is not None:
            self.get_logger().warning(response.message)


def main():
    rclpy.init()
    try:
        rclpy.spin(OnrobotRgJoyButton())
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == "__main__":
    main()

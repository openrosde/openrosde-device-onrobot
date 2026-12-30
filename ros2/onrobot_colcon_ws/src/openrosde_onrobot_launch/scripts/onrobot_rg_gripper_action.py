#!/usr/bin/env python3

"""Serve a control_msgs/action/GripperCommand action for an OnRobot RG gripper.

Any client of that action, such as a teleoperation application, opens and closes an OnRobot RG2
or RG6 with it. The position of a goal becomes an open or a close command, which the node sends to
the command service of onrobot_rg_driver.py (/onrobot_rg/set_command), and the goal ends when the
gripper has stopped.
"""

import rclpy
from control_msgs.action import GripperCommand
from openrosde_onrobot_msgs.srv import SetCommand
from rclpy.action import ActionServer
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node


class OnrobotRgGripperAction(Node):
    def __init__(self):
        super().__init__("onrobot_rg_gripper_action")
        action_name = self.declare_parameter("action_name", "/gripper_controller/gripper_action").value
        gripper_service_name = self.declare_parameter("gripper_service_name", "/onrobot_rg/set_command").value
        self.gripper_open_command = self.declare_parameter("gripper_open_command", "o").value
        self.gripper_close_command = self.declare_parameter("gripper_close_command", "c").value
        # A commanded position at or above this threshold opens the gripper, below it closes.
        self.open_position_threshold = self.declare_parameter("open_position_threshold", 0.05).value

        self.gripper_client = self.create_client(SetCommand, gripper_service_name)
        self.action_server = ActionServer(self, GripperCommand, action_name, self._execute_goal)
        self.get_logger().info("Action '%s' ready, over the service '%s'." % (action_name, gripper_service_name))

    async def _execute_goal(self, goal_handle):
        command = goal_handle.request.command
        success = False
        if self.gripper_client.service_is_ready():
            is_opening = command.position >= self.open_position_threshold
            response = await self.gripper_client.call_async(SetCommand.Request(command=self.gripper_open_command if is_opening else self.gripper_close_command))
            success = response.success
            if not success:
                self.get_logger().warning(response.message)
        else:
            self.get_logger().warning("The service '%s' is not ready." % self.gripper_client.srv_name)

        # Echo the commanded position back in the result, so that the client can tell whether the gripper is open or closed.
        # 'reached_goal' drives that on the client side.
        result = GripperCommand.Result(position=command.position, effort=command.max_effort, stalled=False, reached_goal=success)
        if success:
            goal_handle.succeed()
        else:
            goal_handle.abort()
        return result


def main():
    rclpy.init()
    try:
        rclpy.spin(OnrobotRgGripperAction())
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == "__main__":
    main()

#!/usr/bin/env python3

"""Serve a control_msgs/action/GripperCommand action for an OnRobot RG gripper.

Any client of that action, such as a teleoperation application, opens and closes an OnRobot RG2
or RG6 with it. The position of a goal becomes an open or a close command, which the node sends to
the command service of onrobot_rg_driver.py (/onrobot_rg/set_command), and the goal ends when the
gripper has stopped. A cancel stops the fingers where they are, with its service /onrobot_rg/stop.
"""

import math

import rclpy
from control_msgs.action import GripperCommand
from openrosde_onrobot_msgs.srv import SetCommand
from rclpy.action import ActionServer, CancelResponse
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.task import Future
from std_srvs.srv import Trigger

# Seconds between two stops, which repeat until every canceled goal has ended, since a cancel may reach the driver before the command does.
STOP_PERIOD = 0.2


class OnrobotRgGripperAction(Node):
    def __init__(self):
        super().__init__("onrobot_rg_gripper_action")
        action_name = self.declare_parameter("action_name", "/gripper_controller/gripper_action").value
        gripper_service_name = self.declare_parameter("gripper_service_name", "/onrobot_rg/set_command").value
        self.gripper_open_command = self.declare_parameter("gripper_open_command", "o").value
        self.gripper_close_command = self.declare_parameter("gripper_close_command", "c").value
        # A commanded position at or above this threshold opens the gripper, below it closes.
        self.open_position_threshold = self.declare_parameter("open_position_threshold", 0.05).value
        # Seconds after which a command without an answer counts as lost, such as when the driver died during it, more than the driver takes for any motion.
        self.command_timeout = self.declare_parameter("command_timeout", 30.0).value

        self.gripper_client = self.create_client(SetCommand, gripper_service_name)
        self.stop_client = self.create_client(Trigger, "/onrobot_rg/stop")
        self.stop_timer = self.create_timer(STOP_PERIOD, self._send_stop, autostart=False)
        # Canceled goals that have not ended yet, each with a future that is done once it has.
        self.canceled_goals = {}
        self.action_server = ActionServer(self, GripperCommand, action_name, self._execute_goal, cancel_callback=self._handle_cancel)
        self.get_logger().info("Action '%s' ready, over the service '%s'." % (action_name, gripper_service_name))

    def _handle_cancel(self, goal_handle):
        if not self.stop_client.service_is_ready():
            self.get_logger().error("The service '%s' is not ready, so the gripper cannot stop." % self.stop_client.srv_name)
            return CancelResponse.REJECT
        self.canceled_goals.setdefault(bytes(goal_handle.goal_id.uuid), Future())
        self._send_stop()
        self.stop_timer.reset()
        return CancelResponse.ACCEPT

    def _send_stop(self):
        self.stop_client.call_async(Trigger.Request())

    def _give_up(self, future):
        """End a command that got no answer, with a stop, so that a driver that still holds it does not run it later."""
        if not future.done():
            self._send_stop()
            self.gripper_client.remove_pending_request(future)
            future.set_result(SetCommand.Response(message="The driver of the gripper did not answer in %.0f seconds." % self.command_timeout))

    async def _execute_goal(self, goal_handle):
        command = goal_handle.request.command
        success = False
        # The stops of a goal that was canceled before would also end the command of this one.
        while self.canceled_goals and not goal_handle.is_cancel_requested:
            await next(iter(self.canceled_goals.values()))
        if goal_handle.is_cancel_requested:
            pass
        elif not math.isfinite(command.position):
            self.get_logger().warning("The position of the goal is not a number.")
        elif self.gripper_client.service_is_ready():
            is_opening = command.position >= self.open_position_threshold
            future = self.gripper_client.call_async(SetCommand.Request(command=self.gripper_open_command if is_opening else self.gripper_close_command))
            timer = self.create_timer(self.command_timeout, lambda: self._give_up(future))
            response = await future
            self.destroy_timer(timer)
            success = response.success
            if not success:
                self.get_logger().warning(response.message)
        else:
            self.get_logger().warning("The service '%s' is not ready." % self.gripper_client.srv_name)
        # The command of another canceled goal may still wait in the driver.
        ended = self.canceled_goals.pop(bytes(goal_handle.goal_id.uuid), None)
        if not self.canceled_goals:
            self.stop_timer.cancel()
        if ended is not None:
            ended.set_result(None)

        # Echo the commanded position back in the result, so that the client can tell whether the gripper is open or closed.
        # 'reached_goal' drives that on the client side.
        result = GripperCommand.Result(position=command.position, effort=command.max_effort, stalled=False, reached_goal=success)
        if goal_handle.is_cancel_requested:
            goal_handle.canceled()
        elif success:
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

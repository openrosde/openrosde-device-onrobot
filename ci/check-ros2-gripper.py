#!/usr/bin/env python3

"""Check the nodes of the OnRobot RG gripper on ROS 2 against a simulated OnRobot Compute Box, on the loopback alone, with no launch file and no gripper.

The simulated Compute Box answers over Modbus TCP as the real one, moves its fingers at a steady speed, and may hold an object between them.
The script starts the driver, the gripper action, the joystick button, and the joint states of the package on topics and services under '/openrosde_onrobot_check', which no robot reads, then checks:
- that the driver sends nothing at start, and that the service opens, closes, and sets a width, and answers once the gripper has stopped,
- that it tells an object between the fingers, a command that it does not know, and a safety switch that stopped the gripper,
- that it refuses to change the force on an object after a command that the Compute Box did not confirm,
- that the action and the button drive the same gripper, the button from the real state of the gripper,
- that the stop of the driver and a cancel of the action stop the fingers during a command, also when the cancel comes right after the goal, and that a stop covers the commands that wait,
- that a goal sent right after a cancel still moves the fingers,
- that a goal whose position is not a number moves nothing, and that a goal ends when the driver dies during it,
- and that the angles of the finger joints follow the width, and stay while no status arrives.

Usage: check-ros2-gripper.py
"""

import os
import signal
import subprocess
import sys
import threading
import time

import rclpy
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_prefix
from control_msgs.action import GripperCommand
from control_msgs.msg import GripperCommand as GripperCommandMessage
from openrosde_onrobot_msgs.msg import GripperStatus
from openrosde_onrobot_msgs.srv import SetCommand
from pymodbus.datastore import ModbusServerContext, ModbusSlaveContext, ModbusSparseDataBlock
from pymodbus.server import StartTcpServer
from rclpy.action import ActionClient
from sensor_msgs.msg import JointState, Joy
from std_srvs.srv import Trigger

PREFIX = "/openrosde_onrobot_check"
PORT = 15502

# Seconds after which the action gives up a command without an answer, less than its default so that the check stays short.
COMMAND_TIMEOUT = 8.0


class SimulatedComputeBox(ModbusSparseDataBlock):
    """Registers of an OnRobot Compute Box with an RG2, whose fingers close and open at 1500 tenths of a millimeter per second."""

    SPEED = 1500.0

    # Seconds that a late answer takes, more than the driver waits for one.
    LATE_ANSWER_TIME = 1.5

    def __init__(self):
        self.commands = []
        self.late_answer = None
        self.width = 800.0
        self.target = 800.0
        self.object_width = 0
        self.is_stopped_by_safety = False
        self.time = time.monotonic()
        super().__init__({address: 0 for address in range(0, 400)})

    def update(self):
        step = self.SPEED * (time.monotonic() - self.time)
        self.time = time.monotonic()
        target = max(self.target, self.object_width) if self.target < self.width else self.target
        if not self.is_stopped_by_safety:
            self.width = max(target, self.width - step) if target < self.width else min(target, self.width + step)
        return self.width != target and not self.is_stopped_by_safety

    def delay_answer(self, kind):
        """Answer too late for the driver, once, when the check asked for it."""
        if self.late_answer == kind:
            self.late_answer = None
            time.sleep(self.LATE_ANSWER_TIME)

    def getValues(self, address, count=1):
        self.delay_answer("status")
        # The server of pymodbus adds one to every address.
        registers = [0] * 400
        is_busy = self.update()
        is_holding = not is_busy and self.object_width > 0 and self.target < self.width
        registers[258] = 65536 - 30
        registers[267] = round(self.width)
        registers[268] = int(is_busy) | int(is_holding) << 1 | int(self.is_stopped_by_safety) << 3
        registers[275] = round(self.width)
        return registers[address - 1:address - 1 + count]

    def setValues(self, address, values):
        self.update()
        self.commands.append((address - 1, list(values)))
        if address == 1 and len(values) == 3:
            self.target = float(values[1])
        elif address == 3 and list(values) == [8]:
            self.target = self.width
        self.delay_answer("command")


class PowerRegister(ModbusSparseDataBlock):
    """Register of the Compute Box itself, which restarts the power of the gripper."""

    def __init__(self, compute_box):
        self.compute_box = compute_box
        super().__init__({address: 0 for address in range(0, 10)})

    def setValues(self, address, values):
        if address == 1 and list(values) == [2]:
            self.compute_box.is_stopped_by_safety = False


class GripperCheck:
    def __init__(self, compute_box, restart_driver):
        self.compute_box = compute_box
        self.restart_driver = restart_driver
        self.node = rclpy.create_node("onrobot_check")
        self.status = None
        self.joint_state = None
        self.node.create_subscription(GripperStatus, PREFIX + "/status", lambda message: setattr(self, "status", message), 10)
        self.node.create_subscription(JointState, PREFIX + "/joint_states", lambda message: setattr(self, "joint_state", message), 10)
        self.joy_publisher = self.node.create_publisher(Joy, PREFIX + "/joy", 10)
        self.command_client = self.node.create_client(SetCommand, PREFIX + "/set_command")
        self.restart_client = self.node.create_client(Trigger, "/onrobot_rg/restart_power")
        self.stop_client = self.node.create_client(Trigger, "/onrobot_rg/stop")
        self.action_client = ActionClient(self.node, GripperCommand, PREFIX + "/gripper_action")

    def wait(self, condition, seconds):
        end = time.monotonic() + seconds
        while not condition():
            if time.monotonic() > end:
                return False
            rclpy.spin_once(self.node, timeout_sec=0.05)
        return True

    def result(self, future, seconds=15.0):
        return future.result() if self.wait(future.done, seconds) else None

    def command(self, command):
        response = self.result(self.command_client.call_async(SetCommand.Request(command=command)))
        return (response.success, response.message) if response is not None else (None, "no answer")

    def press(self, width):
        """Press and release the button, and return whether the gripper reached the width."""
        for state in (0, 1, 0):
            self.joy_publisher.publish(Joy(buttons=[0, state]))
            self.wait(lambda: False, 0.2)
        return self.wait(lambda: self.status.width == width and not self.status.busy, 10.0)

    def run(self):
        if not self.wait(lambda: self.status is not None and self.joint_state is not None, 30.0):
            return "no status or no joint states arrive"
        if self.status.width != 800 or self.status.fingertip_offset != -30 or self.compute_box.commands:
            return "the first status is %s after the commands %s" % (self.status, self.compute_box.commands)
        if not self.command_client.wait_for_service(timeout_sec=10.0) or not self.action_client.wait_for_server(timeout_sec=10.0):
            return "the service or the action does not start"

        for command, width, registers in (("o", 1100, [400, 1100, 16]), ("c", 0, [400, 0, 16]), ("550", 550, [400, 550, 16]), ("d", 550, [375, 550, 16])):
            success, message = self.command(command)
            if not success or round(self.compute_box.width) != width or self.compute_box.commands[-1] != (0, registers):
                return "the command '%s' answered '%s' with the fingers at %d and the registers %s" % (command, message, self.compute_box.width, self.compute_box.commands[-1:])
        print("The service opened, closed, and set a width, and answered once the fingers had stopped.")

        expected = 0.785398 + 0.5 * (-0.558505 - 0.785398)
        if not self.wait(lambda: abs(self.joint_state.position[0] - expected) < 0.01, 5.0) or list(self.joint_state.name)[1] != "check_right_outer_knuckle_joint" or abs(self.joint_state.position[1] + expected) > 0.01:
            return "the finger joints are %s in place of %.3f" % (self.joint_state, expected)
        self.compute_box.late_answer = "status"
        if self.wait(lambda: abs(self.joint_state.position[0] - expected) > 0.01, 3.0):
            return "the finger joints jumped to %s while no status arrived" % self.joint_state
        print("The finger joints followed the width, and stayed while no status arrived.")

        count = len(self.compute_box.commands)
        success, message = self.command("open")
        if success or len(self.compute_box.commands) != count:
            return "a command that does not exist answered '%s'" % message

        self.compute_box.object_width = 300
        success, message = self.command("c")
        if not success or "on an object" not in message or round(self.compute_box.width) != 300:
            return "closing on an object answered '%s'" % message
        if not self.press(1100):
            return "the button did not open a gripper that the service had closed on an object"
        self.compute_box.late_answer = "command"
        success, message = self.command("c")
        if success or "did not confirm" not in message:
            return "a command without a confirmation answered '%s'" % message
        self.status = None
        if not self.wait(lambda: self.status is not None and self.status.grip_detected, 10.0):
            return "the gripper did not close on an object after a command without a confirmation: %s" % self.status
        success, message = self.command("i")
        if success or self.compute_box.commands[-1] != (0, [400, 0, 16]):
            return "the command 'i' on an object, after a command without a confirmation, answered '%s' with the registers %s" % (message, self.compute_box.commands[-1:])
        success, message = self.command("o")
        if not success or round(self.compute_box.width) != 1100:
            return "opening after a command without a confirmation answered '%s' with the fingers at %d" % (message, self.compute_box.width)
        print("The driver refused to change the force on an object after a command without a confirmation.")
        self.compute_box.object_width = 0
        if not self.press(0) or not self.press(1100):
            return "the button did not close, then open the gripper"
        print("The button toggled the gripper from its real state.")

        for position, width in ((0.0, 0), (0.1, 1100)):
            goal = GripperCommand.Goal()
            goal.command.position = position
            goal_handle = self.result(self.action_client.send_goal_async(goal))
            result = self.result(goal_handle.get_result_async()) if goal_handle is not None and goal_handle.accepted else None
            if result is None or not result.result.reached_goal or result.result.position != position or round(self.compute_box.width) != width:
                return "the action at %.1f gave %s with the fingers at %d" % (position, result, self.compute_box.width)
        print("The action closed and opened the gripper.")

        future = self.command_client.call_async(SetCommand.Request(command="c"))
        self.wait(lambda: self.compute_box.width < 1000, 5.0)
        stop = self.result(self.stop_client.call_async(Trigger.Request()))
        response = self.result(future)
        if stop is None or not stop.success or response is None or response.success or "stopped at" not in response.message or not 0 < self.compute_box.width < 1000:
            return "a stop during a command gave %s and %s with the fingers at %d" % (stop, response, self.compute_box.width)
        success, message = self.command("o")
        futures = [self.command_client.call_async(SetCommand.Request(command=command)) for command in ("500", "c")]
        self.wait(lambda: self.compute_box.width < 1000, 5.0)
        stop = self.result(self.stop_client.call_async(Trigger.Request()))
        responses = [self.result(future) for future in futures]
        self.wait(lambda: False, 1.0)
        if not success or stop is None or None in responses or any(response.success for response in responses) or not 500 < self.compute_box.width < 1000:
            return "a stop during a command, with another one that waits, gave %s and %s with the fingers at %d" % (stop, responses, self.compute_box.width)
        for seconds in (0.3, 0.0, 0.0, 0.0):
            success, message = self.command("o")
            goal_handle = self.result(self.action_client.send_goal_async(GripperCommand.Goal()))
            if not success or goal_handle is None or not goal_handle.accepted:
                return "the gripper answered '%s' after a stop, and the action %s" % (message, goal_handle)
            self.wait(lambda: False, seconds)
            answer = self.result(goal_handle.cancel_goal_async())
            result = self.result(goal_handle.get_result_async())
            if answer is None or not answer.goals_canceling or result is None or result.status != GoalStatus.STATUS_CANCELED or not self.compute_box.width > 0:
                return "a cancel after %.1f s gave %s and %s with the fingers at %d" % (seconds, answer, result, self.compute_box.width)
        # Cancel a goal while the one before still runs, whose command then reaches the driver after the cancel.
        success, message = self.command("o")
        goal_handles = [self.result(self.action_client.send_goal_async(GripperCommand.Goal(command=GripperCommandMessage(position=position)))) for position in (0.0, 0.1)]
        self.wait(lambda: self.compute_box.width < 900, 5.0)
        answers = [self.result(goal_handle.cancel_goal_async()) for goal_handle in goal_handles]
        results = [self.result(goal_handle.get_result_async()) for goal_handle in goal_handles]
        self.wait(lambda: False, 1.0)
        if not success or None in answers or any(result is None or result.status != GoalStatus.STATUS_CANCELED for result in results) or not 0 < self.compute_box.width < 1000:
            return "a cancel of two goals gave %s with the fingers at %d" % (results, self.compute_box.width)
        print("A stop and a cancel stopped the fingers during a command.")
        for _ in range(3):
            success, message = self.command("o")
            goal_handle = self.result(self.action_client.send_goal_async(GripperCommand.Goal()))
            self.wait(lambda: self.compute_box.width < 1000, 5.0)
            goal_handle.cancel_goal_async()
            next_goal_handle = self.result(self.action_client.send_goal_async(GripperCommand.Goal(command=GripperCommandMessage(position=0.1))))
            result = self.result(next_goal_handle.get_result_async())
            if not success or result is None or result.status != GoalStatus.STATUS_SUCCEEDED or round(self.compute_box.width) != 1100:
                return "a goal right after a cancel gave %s with the fingers at %d" % (result, self.compute_box.width)
        print("A goal right after a cancel moved the fingers.")

        count = len(self.compute_box.commands)
        goal_handle = self.result(self.action_client.send_goal_async(GripperCommand.Goal(command=GripperCommandMessage(position=float("nan")))))
        result = self.result(goal_handle.get_result_async())
        if result is None or result.status != GoalStatus.STATUS_ABORTED or len(self.compute_box.commands) != count:
            return "a goal whose position is not a number gave %s" % result
        success, message = self.command("o")
        goal_handle = self.result(self.action_client.send_goal_async(GripperCommand.Goal()))
        self.wait(lambda: self.compute_box.width < 1000, 5.0)
        self.restart_driver()
        result = self.result(goal_handle.get_result_async(), COMMAND_TIMEOUT + 5.0)
        if not success or result is None or result.status != GoalStatus.STATUS_ABORTED:
            return "a goal whose driver died gave %s" % result
        goal_handle = self.result(self.action_client.send_goal_async(GripperCommand.Goal(command=GripperCommandMessage(position=0.1))))
        result = self.result(goal_handle.get_result_async())
        if result is None or result.status != GoalStatus.STATUS_SUCCEEDED or round(self.compute_box.width) != 1100:
            return "the goal after the death of the driver gave %s with the fingers at %d" % (result, self.compute_box.width)
        print("The action refused a position that is not a number, and gave up a goal whose driver had died.")

        self.compute_box.is_stopped_by_safety = True
        success, message = self.command("c")
        if success or "safety" not in message:
            return "a gripper that its safety switch stopped answered '%s'" % message
        response = self.result(self.restart_client.call_async(Trigger.Request()))
        success, message = self.command("c")
        if response is None or not response.success or not success:
            return "the gripper still answered '%s' after the restart of its power" % message
        print("The driver refused to move a gripper that its safety switch had stopped, until its power restarted.")
        return None


def main():
    compute_box = SimulatedComputeBox()
    context = ModbusServerContext(slaves={65: ModbusSlaveContext(hr=compute_box), 63: ModbusSlaveContext(hr=PowerRegister(compute_box))}, single=False)
    threading.Thread(target=StartTcpServer, kwargs={"context": context, "address": ("127.0.0.1", PORT)}, daemon=True).start()

    # Start the nodes that the package installs, on names of their own.
    library = os.path.join(get_package_prefix("openrosde_onrobot_launch"), "lib", "openrosde_onrobot_launch")
    arguments = {
        "onrobot_rg_driver.py": ["-p", "ip:=127.0.0.1", "-p", "port:=%d" % PORT, "-p", "status_topic:=" + PREFIX + "/status", "-p", "service_name:=" + PREFIX + "/set_command"],
        "onrobot_rg_gripper_action.py": ["-p", "action_name:=" + PREFIX + "/gripper_action", "-p", "gripper_service_name:=" + PREFIX + "/set_command", "-p", "command_timeout:=%.1f" % COMMAND_TIMEOUT],
        "onrobot_rg_joy_button.py": ["-p", "joy_topic:=" + PREFIX + "/joy", "-p", "status_topic:=" + PREFIX + "/status", "-p", "gripper_service_name:=" + PREFIX + "/set_command"],
        "onrobot_rg_joint_states.py": ["-p", "prefix:=check_", "-p", "status_topic:=" + PREFIX + "/status", "-r", "/joint_states:=" + PREFIX + "/joint_states"],
    }

    def start(name):
        return subprocess.Popen([os.path.join(library, name), "--ros-args"] + arguments[name])

    def restart_driver():
        processes[0].kill()
        processes[0].wait()
        processes[0] = start("onrobot_rg_driver.py")

    processes = [start(name) for name in arguments]
    try:
        rclpy.init()
        failure = GripperCheck(compute_box, restart_driver).run()
        for name, process in zip(arguments, processes):
            if process.poll() is not None:
                failure = "'%s' stopped with the exit code %d" % (name, process.returncode)
    finally:
        for process in processes:
            process.send_signal(signal.SIGINT)
        for process in processes:
            process.wait(timeout=10)
    if failure is not None:
        print("Error: The OnRobot gripper fails on ROS 2: " + failure + ".")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

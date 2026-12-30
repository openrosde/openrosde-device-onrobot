#!/usr/bin/env python3

"""Drive an OnRobot RG2 or RG6 gripper behind one status topic and one command service.

The parameter backend selects what moves the fingers:
- compute_box: the real gripper, through Modbus TCP to the OnRobot Compute Box at ip and port,
- simulated: no gripper, a width that goes straight to its target,
- gazebo: the finger joint of a gripper in Gazebo, through a trajectory controller of ros2_control.

The node publishes openrosde_onrobot_msgs/msg/GripperStatus on /OnRobotRGInput, and serves
/onrobot_rg/set_command, whose answer comes once the gripper has stopped, and /onrobot_rg/stop,
which stops the fingers during a command. It sends no command of its own, apart from the
parameter initial_command, which is empty by default.

The registers of the OnRobot Compute Box and the meaning of the commands follow the packages
onrobot_rg_control and onrobot_rg_modbus_tcp of the Harada Laboratory of Osaka University,
https://github.com/UOsaka-Harada-Laboratory/onrobot (MIT License, Copyright (c) 2022 Takuya Kiyokawa).
"""

import socket
import struct
import threading
import time

import rclpy
from openrosde_onrobot_msgs.msg import GripperStatus
from openrosde_onrobot_msgs.srv import SetCommand
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

# Limits of each gripper: the width in 1/10 millimeters, the force in 1/10 newtons, and the angle of 'finger_joint' of 'onrobot_rg_description' when the gripper is open and closed.
GRIPPERS = {
    "rg2": {"max_width": 1100, "max_force": 400, "open_angle": -0.558505, "closed_angle": 0.785398},
    "rg6": {"max_width": 1600, "max_force": 1200, "open_angle": -0.628319, "closed_angle": 0.628319},
}

# Force that one 'i' or 'd' command adds or removes, in 1/10 newtons.
FORCE_STEP = 25

# Seconds that a motion may take to start, then to end.
MOTION_START_TIME = 0.5
MOTION_TIMEOUT = 10.0

# Commands that the driver takes at once, the running one and those that wait for their turn, each of which holds a thread.
MAX_COMMANDS = 4


class ComputeBoxBackend:
    """Modbus TCP client of the OnRobot Compute Box."""

    COMMAND_ADDRESS = 0
    STATUS_ADDRESS = 258
    STATUS_COUNT = 18
    # Move to a width that takes the offset of the fingertips into account.
    GRIP_WITH_OFFSET = 16
    # Stop the fingers where they are, with the third register of the commands alone.
    CONTROL_ADDRESS = 2
    STOP = 8
    # Device of the Compute Box itself, whose register 0 restarts the power of the grippers when it holds 2.
    POWER_DEVICE = 63
    RECONNECTION_PERIOD = 2.0

    def __init__(self, node):
        from pymodbus.client import ModbusTcpClient
        from pymodbus.exceptions import ModbusException

        self.logger = node.get_logger()
        self.modbus_exception = ModbusException
        self.address = node.declare_parameter("ip", "192.168.1.1").value
        port = node.declare_parameter("port", 502).value
        self.changer_address = node.declare_parameter("changer_addr", 65).value
        self.client = ModbusTcpClient(self.address, port=port, timeout=1, retries=0)
        self.lock = threading.Lock()
        self.is_connected = None
        self.next_connection_time = 0.0

    def _connect(self):
        if self.client.connected:
            return True
        if not self.client.connect():
            return False
        # Drop what a broken connection still holds when it closes, since the system would otherwise deliver a command that failed long ago once the link is back.
        self.client.socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        return True

    def _request(self, call, is_urgent=False):
        """Return the answer of the Compute Box, or None while it does not answer, which only an urgent call tries again at once."""
        with self.lock:
            if not self.is_connected and not is_urgent:
                if time.monotonic() < self.next_connection_time:
                    return None
                self.next_connection_time = time.monotonic() + self.RECONNECTION_PERIOD
            try:
                answer = call(self.client) if self._connect() else None
            except (self.modbus_exception, OSError):
                answer = None
            if answer is not None and answer.isError():
                answer = None
            if answer is None:
                self.client.close()
            if (answer is not None) != self.is_connected:
                self.is_connected = answer is not None
                if self.is_connected:
                    self.logger.info("The OnRobot Compute Box answers at %s." % self.address)
                else:
                    self.logger.warning("The OnRobot Compute Box does not answer at %s, trying again every %d seconds." % (self.address, self.RECONNECTION_PERIOD))
            return answer

    def read_status(self):
        answer = self._request(lambda client: client.read_holding_registers(self.STATUS_ADDRESS, count=self.STATUS_COUNT, slave=self.changer_address))
        if answer is None:
            return None
        registers = answer.registers
        bits = registers[10]
        return GripperStatus(
            fingertip_offset=registers[0] - 65536 if registers[0] > 32767 else registers[0],
            finger_width=registers[9],
            width=registers[17],
            busy=bool(bits & 0x01),
            grip_detected=bool(bits & 0x02),
            safety_switch_1_pushed=bool(bits & 0x04),
            safety_circuit_1_triggered=bool(bits & 0x08),
            safety_switch_2_pushed=bool(bits & 0x10),
            safety_circuit_2_triggered=bool(bits & 0x20),
            safety_error=bool(bits & 0x40),
        )

    def move(self, width, force):
        return self._request(lambda client: client.write_registers(self.COMMAND_ADDRESS, [force, width, self.GRIP_WITH_OFFSET], slave=self.changer_address)) is not None

    def stop(self):
        return self._request(lambda client: client.write_registers(self.CONTROL_ADDRESS, [self.STOP], slave=self.changer_address), is_urgent=True) is not None

    def restart_power(self):
        return self._request(lambda client: client.write_registers(0, [2], slave=self.POWER_DEVICE)) is not None


class SimulatedBackend:
    """Gripper that reaches every width at once."""

    def __init__(self, node):
        self.width = GRIPPERS[node.gripper]["max_width"]

    def read_status(self):
        return GripperStatus(finger_width=self.width, width=self.width)

    def move(self, width, force):
        self.width = width
        return True

    def stop(self):
        return True

    def restart_power(self):
        return True


class GazeboBackend:
    """Finger joint of a gripper in Gazebo, through a trajectory controller."""

    # Speed under which the joint stands still, in radians per second, and distance to its target that an object between the fingers leaves, in radians.
    STILL_VELOCITY = 0.05
    GRIP_DISTANCE = 0.03

    # Speed of the joint, in radians per second, which the joints that follow it can keep up with.
    SPEED = 1.5

    # Distance to keep from the limits of the joint, in radians, since Gazebo no longer moves a joint that has reached one, and the joints that follow 'finger_joint' overshoot their target.
    LIMIT_MARGIN = 0.03

    def __init__(self, node):
        self.max_width = GRIPPERS[node.gripper]["max_width"]
        self.closed_angle = GRIPPERS[node.gripper]["closed_angle"] - self.LIMIT_MARGIN
        self.open_angle = GRIPPERS[node.gripper]["open_angle"] + self.LIMIT_MARGIN
        self.joint_name = node.declare_parameter("prefix", "").value + "finger_joint"
        command_topic = node.declare_parameter("command_topic", "/onrobot_%s_trajectory_controller/joint_trajectory" % node.gripper).value
        self.publisher = node.create_publisher(JointTrajectory, command_topic, 1)
        self.subscription = node.create_subscription(JointState, "/joint_states", self._handle_joint_states, 10, callback_group=MutuallyExclusiveCallbackGroup())
        self.position = None
        self.velocity = 0.0
        self.target = None
        self.end_time = 0.0

    def _handle_joint_states(self, message):
        if self.joint_name in message.name:
            index = message.name.index(self.joint_name)
            self.velocity = message.velocity[index] if index < len(message.velocity) else 0.0
            self.position = message.position[index]

    def read_status(self):
        if self.position is None:
            return None
        ratio = max(0.0, min(1.0, (self.position - self.closed_angle) / (self.open_angle - self.closed_angle)))
        width = round(ratio * self.max_width)
        is_busy = time.monotonic() < self.end_time or abs(self.velocity) > self.STILL_VELOCITY
        is_blocked = self.target is not None and not is_busy and abs(self.position - self.target) > self.GRIP_DISTANCE
        return GripperStatus(finger_width=width, width=width, busy=is_busy, grip_detected=is_blocked)

    def move(self, width, force):
        if self.position is None or self.publisher.get_subscription_count() == 0:
            return False
        self._send(self.closed_angle + width / self.max_width * (self.open_angle - self.closed_angle))
        return True

    def stop(self):
        if self.position is None:
            return False
        self._send(self.position)
        return True

    def _send(self, target):
        self.target = target
        duration = max(0.1, abs(self.target - self.position) / self.SPEED)
        self.end_time = time.monotonic() + duration
        point = JointTrajectoryPoint(positions=[self.target], time_from_start=Duration(seconds=duration).to_msg())
        self.publisher.publish(JointTrajectory(joint_names=[self.joint_name], points=[point]))

    def restart_power(self):
        return True


BACKENDS = {"compute_box": ComputeBoxBackend, "simulated": SimulatedBackend, "gazebo": GazeboBackend}


class OnrobotRgDriver(Node):
    def __init__(self):
        super().__init__("onrobot_rg_driver")
        self.gripper = self.declare_parameter("gripper", "rg2").value
        if self.gripper not in GRIPPERS:
            raise ValueError("The gripper '%s' is not one of: %s." % (self.gripper, ", ".join(GRIPPERS)))
        backend = self.declare_parameter("backend", "compute_box").value
        if backend not in BACKENDS:
            raise ValueError("The backend '%s' is not one of: %s." % (backend, ", ".join(BACKENDS)))
        self.max_width = GRIPPERS[self.gripper]["max_width"]
        self.max_force = GRIPPERS[self.gripper]["max_force"]
        self.initial_command = self.declare_parameter("initial_command", "").value
        publish_rate = self.declare_parameter("publish_rate", 10.0).value
        service_name = self.declare_parameter("service_name", "/onrobot_rg/set_command").value
        status_topic = self.declare_parameter("status_topic", "/OnRobotRGInput").value

        self.backend = BACKENDS[backend](self)
        self.force = self.max_force
        self.target_width = None
        self.status = None
        self.status_count = 0
        self.status_condition = threading.Condition()
        self.stop_count = 0
        self.stop_lock = threading.Lock()

        # The service waits for the status of the gripper, so the two run side by side, and each command waits in a thread of its own for the end of those before.
        command_group = ReentrantCallbackGroup()
        self.command_lock = threading.Lock()
        self.command_slots = threading.Semaphore(MAX_COMMANDS)
        self.status_publisher = self.create_publisher(GripperStatus, status_topic, 10)
        self.status_timer = self.create_timer(1.0 / publish_rate, self._update_status, callback_group=MutuallyExclusiveCallbackGroup())
        self.command_service = self.create_service(SetCommand, service_name, self._handle_set_command, callback_group=command_group)
        self.restart_service = self.create_service(Trigger, "/onrobot_rg/restart_power", self._handle_restart_power, callback_group=command_group)
        # A stop never waits for the end of a command.
        self.stop_service = self.create_service(Trigger, "/onrobot_rg/stop", self._handle_stop, callback_group=MutuallyExclusiveCallbackGroup())
        if self.initial_command:
            self.initial_timer = self.create_timer(1.0, self._send_initial_command, callback_group=MutuallyExclusiveCallbackGroup())

    def _update_status(self):
        status = self.backend.read_status()
        with self.status_condition:
            self.status = status
            self.status_count += 1
            self.status_condition.notify_all()
        if status is not None:
            self.status_publisher.publish(status)

    def _wait_for_next_status(self):
        """Return the status that the gripper gives after this call, or None when it gives none."""
        with self.status_condition:
            # A reading that was already under way may be older than the last command, so wait for the one after it.
            count = self.status_count + 2
            self.status_condition.wait_for(lambda: self.status_count >= count, timeout=5.0)
            return self.status if self.status_count >= count else None

    def _wait_until_still(self, start_time):
        """Return the status of the gripper once it has stopped, or None when it gives none or never stops."""
        begin = time.monotonic()
        has_moved = False
        while time.monotonic() - begin < MOTION_TIMEOUT:
            status = self._wait_for_next_status()
            if status is None:
                return None
            if status.busy:
                has_moved = True
            elif has_moved or time.monotonic() - begin >= start_time:
                return status
        return None

    def _read_command(self, command, status):
        """Return the width and the force of a command, or None when it is not one."""
        if command == "c":
            return 0, self.max_force
        if command == "o":
            return self.max_width, self.max_force
        if command in ("i", "d"):
            width = status.width if self.target_width is None else self.target_width
            force = self.force + (FORCE_STEP if command == "i" else -FORCE_STEP)
            return width, max(0, min(self.max_force, force))
        try:
            return max(0, min(self.max_width, round(float(command)))), self.max_force
        except (ValueError, OverflowError):
            return None

    def _set_command(self, command):
        """Send a command to the gripper once those before it have ended, wait until it stops, and return whether it did, with a message."""
        # A stop also covers the commands that wait for their turn.
        stop_count = self.stop_count
        if not self.command_slots.acquire(blocking=False):
            return False, "Too many commands wait for the gripper."
        try:
            with self.command_lock:
                return self._run_command(command, stop_count)
        finally:
            self.command_slots.release()

    def _run_command(self, command, stop_count):
        status = self._wait_until_still(0.0)
        if status is None:
            return False, "The gripper gives no status, or does not stop."
        target = self._read_command(command.strip().lower(), status)
        if target is None:
            return False, "The command '%s' is not 'o', 'c', 'i', 'd', or a width in 1/10 millimeters." % command
        if status.safety_circuit_1_triggered or status.safety_circuit_2_triggered:
            return False, "A safety switch of the gripper stopped it: clear the fingers, then call '/onrobot_rg/restart_power'."
        if command.strip().lower() in ("i", "d") and self.target_width is None and status.grip_detected:
            return False, "Nothing tells to which width the gripper squeezes its object after a stop, a command without a confirmation, or a new start of the driver, so send 'c' or 'o' first."
        with self.stop_lock:
            if self.stop_count != stop_count:
                return False, "A stop came before the command."
            is_taken = self.backend.move(*target)
        if not is_taken:
            # The gripper may hold the width of this command or of the one before.
            self.target_width = None
            return False, "The gripper did not confirm the command, so it may move or not."
        self.target_width, self.force = target
        status = self._wait_until_still(MOTION_START_TIME)
        if status is None:
            return False, "The gripper took the command, then gave no status, or did not stop."
        if status.safety_circuit_1_triggered or status.safety_circuit_2_triggered:
            return False, "A safety switch of the gripper stopped it during the motion."
        if self.stop_count != stop_count:
            self.target_width = None
            return False, "The gripper was stopped at a width of %.1f mm." % (status.width / 10.0)
        return True, "The gripper stopped at a width of %.1f mm%s." % (status.width / 10.0, ", on an object" if status.grip_detected else "")

    def _handle_set_command(self, request, response):
        response.success, response.message = self._set_command(request.command)
        self.get_logger().info("Command '%s': %s" % (request.command, response.message))
        return response

    def _handle_restart_power(self, request, response):
        with self.command_lock:
            response.success = self.backend.restart_power()
        response.message = "The power of the grippers restarts." if response.success else "The OnRobot Compute Box does not answer."
        return response

    def _handle_stop(self, request, response):
        with self.stop_lock:
            self.stop_count += 1
            response.success = self.backend.stop()
        response.message = "The gripper stops." if response.success else "The gripper did not confirm the stop."
        self.get_logger().info(response.message)
        return response

    def _send_initial_command(self):
        """Send the initial command until the gripper takes it or somebody stops it, then never again."""
        success, message = self._set_command(self.initial_command)
        if success or self.stop_count > 0:
            self.initial_timer.cancel()
            self.get_logger().info("Initial command '%s': %s" % (self.initial_command, message))


def main():
    rclpy.init()
    try:
        rclpy.spin(OnrobotRgDriver(), executor=MultiThreadedExecutor(num_threads=MAX_COMMANDS + 4))
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == "__main__":
    main()

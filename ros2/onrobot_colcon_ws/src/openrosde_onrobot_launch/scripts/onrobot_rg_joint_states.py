#!/usr/bin/env python3

"""Publish the joint states of the fingers of an OnRobot RG gripper on /joint_states.

While the status of the gripper arrives on /OnRobotRGInput, the node turns its width into the angles
of the six finger joints. Otherwise it publishes the angles of the last width, or zero positions until
a first status arrives, for the joints that no other node publishes, so that robot_state_publisher can
still compute the frame of every link of the gripper.
It never overrides the joint states of another publisher.
"""

import collections
import time

import rclpy
from openrosde_onrobot_msgs.msg import GripperStatus
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState

# Joints of the fingers in the descriptions of 'onrobot_rg_description', without their prefix, with the multiplier of the '<mimic>' that ties each one to 'finger_joint'.
FINGER_JOINTS = {
    "finger_joint": 1.0,
    "right_outer_knuckle_joint": -1.0,
    "left_inner_knuckle_joint": -1.0,
    "right_inner_knuckle_joint": -1.0,
    "left_inner_finger_joint": 1.0,
    "right_inner_finger_joint": 1.0,
}

# Width of each gripper when it is open, in 1/10 millimeters, and angle of its 'finger_joint' when it is open and closed.
GRIPPERS = {
    "rg2": {"max_width": 1100.0, "open_angle": -0.558505, "closed_angle": 0.785398},
    "rg6": {"max_width": 1600.0, "open_angle": -0.628319, "closed_angle": 0.628319},
}


class OnrobotRgJointStates(Node):
    def __init__(self):
        super().__init__("onrobot_rg_joint_states")
        prefix = self.declare_parameter("prefix", "").value
        self.limits = GRIPPERS[self.declare_parameter("gripper", "rg2").value]
        self.timeout = self.declare_parameter("timeout_sec", 0.5).value
        self.status_timeout = self.declare_parameter("status_timeout_sec", 0.5).value
        publish_rate = self.declare_parameter("publish_rate_hz", 30.0).value
        status_topic = self.declare_parameter("status_topic", "/OnRobotRGInput").value

        self.joints = {prefix + name: multiplier for name, multiplier in FINGER_JOINTS.items()}
        self.last_seen_times = dict.fromkeys(self.joints, float("-inf"))
        self.status_time = float("-inf")
        self.width = None
        # Remember the stamps of the messages of this node, which it receives back on '/joint_states'.
        self.own_stamps = collections.deque(maxlen=200)

        self.publisher = self.create_publisher(JointState, "/joint_states", 10)
        self.joint_subscription = self.create_subscription(JointState, "/joint_states", self._handle_joint_states, 20)
        self.status_subscription = self.create_subscription(GripperStatus, status_topic, self._handle_status, 10)
        self.timer = self.create_timer(1.0 / publish_rate, self._publish_joint_states)

    def _handle_joint_states(self, message):
        if (message.header.stamp.sec, message.header.stamp.nanosec) in self.own_stamps:
            return
        for name in message.name:
            if name in self.last_seen_times:
                self.last_seen_times[name] = time.monotonic()

    def _handle_status(self, status):
        self.width = float(status.width)
        self.status_time = time.monotonic()

    def _publish_joint_states(self):
        now = time.monotonic()
        angle = 0.0
        if self.width is not None:
            ratio = max(0.0, min(1.0, self.width / self.limits["max_width"]))
            angle = self.limits["closed_angle"] + ratio * (self.limits["open_angle"] - self.limits["closed_angle"])
        has_status = now - self.status_time <= self.status_timeout
        positions = {name: multiplier * angle for name, multiplier in self.joints.items() if has_status or now - self.last_seen_times[name] > self.timeout}
        if not positions:
            return

        message = JointState(name=list(positions), position=list(positions.values()))
        message.header.stamp = self.get_clock().now().to_msg()
        self.own_stamps.append((message.header.stamp.sec, message.header.stamp.nanosec))
        self.publisher.publish(message)


def main():
    rclpy.init()
    try:
        rclpy.spin(OnrobotRgJointStates())
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


if __name__ == "__main__":
    main()

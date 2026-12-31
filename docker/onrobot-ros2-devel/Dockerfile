# General guidelines and recommendations for writing 'Dockerfile':
# https://docs.docker.com/engine/userguide/eng-image/dockerfile_best-practices/

################################################################################

# Inherit from the image below this layer, given by 'BUILD-DOCKER-IMAGE.bash' of OpenRoSDE.
ARG OPENROSDE_PARENT_IMAGE
FROM ${OPENROSDE_PARENT_IMAGE}

################################################################################

# Install the OnRobot RG2/RG6 grippers ROS dependencies.

# Gather the packages of the simulated gripper from the ROS repositories.
RUN apt-get update && apt-get install -y --no-install-recommends \
  ros-lyrical-gz-ros2-control \
  ros-lyrical-joint-state-broadcaster \
  ros-lyrical-joint-trajectory-controller \
  ros-lyrical-ros2-control \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

# Gather the Modbus client of the OnRobot Compute Box from the Ubuntu repositories.
RUN apt-get update && apt-get install -y --no-install-recommends \
  python3-pymodbus \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

################################################################################

# Embed the commit hash of this Dockerfile for traceability.
ARG OPENROSDE_DOCKERFILE_COMMIT_SHORT_SHA

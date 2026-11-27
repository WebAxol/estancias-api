#!/bin/bash
# Run pytest with ROS plugins disabled
cd "$(dirname "$0")"
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest \
    -p no:ament_xmllint \
    -p no:ament_flake8 \
    -p no:ament_pep257 \
    -p no:ament_copyright \
    -p no:launch_testing_ros \
    -p no:ament_lint \
    "$@"

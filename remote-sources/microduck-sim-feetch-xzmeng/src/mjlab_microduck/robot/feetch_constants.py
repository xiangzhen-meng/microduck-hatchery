"""Feetech HD1910 BAM configs for XgoDuck walking and MicroDuck roulade."""

from dataclasses import replace
from pathlib import Path

from mjlab_microduck.actuator.hd1910_bam import HD1910BamActuatorCfg
from .xgoduck_constants import XGODUCK_WALK_ROBOT_CFG
from .microduck_constants import MICRODUCK_STANDUP_ROBOT_CFG

FEETCH_HD1910_JSON = (
    Path(__file__).parent / "xgoduck" / "params" / "ftservo_hd1910_m6.json"
)

# P=32 is the manufacturer's controller default, not a measurement of the
# user's servo. Its D/I response is not modelled. Battery sag and policy delay
# retain the Luwu baseline assumptions; JSON command_delay is a bench-fit value.
FEETCH_HD1910_ACTUATORS = HD1910BamActuatorCfg(
    json_path=str(FEETCH_HD1910_JSON),
    target_names_expr=(r"^(?!passive_).*",),
    kp_fw=32.0,
    vin_range=(7.4, 8.0),
    vin_drop_gain_range=(0.0, 0.2),
    vin_min=7.0,
    delay_min_lag=3,
    delay_max_lag=6,
)

FEETCH_WALK_ROBOT_CFG = replace(
    XGODUCK_WALK_ROBOT_CFG,
    articulation=replace(
        XGODUCK_WALK_ROBOT_CFG.articulation,
        actuators=(FEETCH_HD1910_ACTUATORS,),
    ),
)

# The forward-roll task uses the MicroDuck collision model and HOME pose from
# the reference roulade environment, but replaces the original BAM actuator
# with the Feetech HD1910 model used by this workspace's walking task.
FEETCH_ROULADE_ROBOT_CFG = replace(
    MICRODUCK_STANDUP_ROBOT_CFG,
    articulation=replace(
        MICRODUCK_STANDUP_ROBOT_CFG.articulation,
        actuators=(FEETCH_HD1910_ACTUATORS,),
    ),
)

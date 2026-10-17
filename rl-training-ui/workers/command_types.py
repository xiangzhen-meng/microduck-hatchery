"""Shared command classification; posture flags must never become velocity targets."""
_SUPPORTED = {
    ('mjlab.tasks.velocity.mdp.velocity_command', 'UniformVelocityCommand'): 'velocity',
    ('mjlab_microduck.tasks.mdp', 'VelocityCommandCommandOnly'): 'velocity',
    ('mjlab_microduck.tasks.mdp', 'WalkingVelocityCommand'): 'velocity',
    ('mjlab_microduck.tasks.mdp', 'SitStandCommand'): 'posture',
    ('mjlab_microduck.tasks.mdp', 'UniformPoseCommand'): 'pose',
}


def command_kind(term):
    return _SUPPORTED.get((type(term).__module__, type(term).__name__))

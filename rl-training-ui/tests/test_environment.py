import dataclasses
import unittest
from types import SimpleNamespace
from adapters.environment_description import describe_environment, selected_config
from adapters.run_config import flatten
from tests.test_studio import check_schema


class EnvironmentTests(unittest.TestCase):
    def describe(self, env):
        values = flatten({'env': env, 'agent': {'num_steps_per_env': 24}})
        result = describe_environment(values, {k: 'params/effective_config.json' for k in values})
        check_schema(result, 'environment')
        return result

    def test_saved_flat_terrain_and_real_command_ranges(self):
        result = self.describe({'scene': {'terrain': {'terrain_type': 'plane', 'max_init_terrain_level': 5}},
                                'commands': {'twist': {'ranges': {'lin_vel_x': [-.4, .4]}, 'resampling_time_range': [3, 8]}}})
        self.assertEqual(result['terrain']['type'], 'plane')
        self.assertEqual(result['terrain']['roughness'], [])
        self.assertNotIn('初始最大地形等级', [f['label'] for f in result['terrain']['fields']])
        self.assertEqual(result['commands'][0]['fields'][0]['value'], [-.4, .4])
        self.assertEqual(result['source_files'], ['params/effective_config.json'])

    def test_disturbance_and_tracking_stages_keep_their_content(self):
        result = self.describe({'curriculum': {
            'push': {'func': {'callable': 'mjlab_microduck.tasks.mdp.push_curriculum'}, 'params': {'push_stages': [
                {'step': 0, 'velocity_range': {'x': [-.1, .1], 'y': [-.2, .2]}},
                {'step': 12000, 'velocity_range': {'x': [-.5, .5], 'y': [-.6, .6]}}]}},
            'track': {'func': {'callable': 'mjlab_microduck.tasks.mdp.velocity_tracking_std_curriculum'},
                      'params': {'std_stages': [{'step': 0, 'std': .5}, {'step': 24000, 'std': .2}]}}}})
        push, track = result['curricula']
        self.assertEqual(push['stages'][1]['logged_value'], .5)
        self.assertEqual(push['stages'][1]['values']['velocity_range']['y'], [-.6, .6])
        self.assertEqual(push['stages'][1]['nominal_iteration'], 500)
        self.assertEqual(track['stages'][1]['logged_value'], .2)
        self.assertEqual(track['comparison'], '>')

    def test_ambiguous_generic_parameters_are_not_invented(self):
        result = self.describe({'curriculum': {'init': {
            'func': {'callable': 'mjlab_microduck.tasks.mdp.event_param_curriculum'},
            'params': {'param_stages': [{'step': 0, 'params': {'crouch_prob': 0, 'prone_prob': .2}}]}}}})
        course = result['curricula'][0]
        self.assertIsNone(course['stages'][0]['logged_value'])
        self.assertEqual(course['stages'][0]['values']['params']['prone_prob'], .2)

    def test_roughness_is_saved_generator_configuration(self):
        result = self.describe({'scene': {'terrain': {'terrain_type': 'generator', 'terrain_generator': {
            'difficulty_range': [0, 1], 'sub_terrains': {'rough': {'height_range': [.01, .05], 'proportion': .7}}}}}})
        self.assertEqual(result['terrain']['roughness'][0]['name'], 'rough')
        self.assertEqual(result['terrain']['roughness'][0]['fields'][0]['value'], [.01, .05])

    def test_registry_serialization_stays_separate_and_does_not_build(self):
        @dataclasses.dataclass
        class Terrain:
            terrain_type: str = 'plane'
        env = SimpleNamespace(scene=SimpleNamespace(terrain=Terrain()), sim=SimpleNamespace(mujoco=SimpleNamespace(timestep=.005)),
                              decimation=4, episode_length_s=20, commands={}, curriculum={}, events={}, terminations={})
        values = flatten(selected_config(env, SimpleNamespace(num_steps_per_env=24)))
        result = describe_environment(values, {k: 'registered source' for k in values}, 'registered')
        self.assertEqual(result['origin'], 'registered')
        self.assertEqual(result['terrain']['type'], 'plane')
        self.assertEqual(result['timing'][-1]['value'], .005)

    def test_unavailable_snapshot_keeps_empty_sections(self):
        result = describe_environment({'agent.num_steps_per_env': 24})
        check_schema(result, 'environment')
        self.assertFalse(result['available'])
        self.assertEqual(result['curricula'], [])

    def test_adaptive_terrain_uses_mean_level_tag(self):
        result = self.describe({'curriculum': {'terrain_levels': {
            'func': {'callable': 'mjlab.tasks.velocity.mdp.curriculums.terrain_levels_vel'},
            'params': {'command_name': 'twist'}}}})
        course = result['curricula'][0]
        self.assertEqual(course['metric_tag'], 'Curriculum/terrain_levels/mean')
        self.assertEqual(course['adaptive_stage_label'], '平均等级')
        self.assertEqual(course['kind'], 'adaptive')

    def test_recovery_stage_uses_saved_zero_based_index_not_iteration(self):
        saved = [
            {'progression': 'iterations', 'duration_iterations': 2000, 'push_velocity': .04},
            {'progression': 'iterations', 'duration_iterations': 2000, 'push_velocity': .06},
            {'progression': 'success', 'required_windows': 2, 'thresholds': [.7, .6, .5]},
        ]
        course = self.describe({'curriculum': {'recovery_teacher': {
            'func': {'callable': 'mjlab_microduck.tasks.mdp.recovery_teacher_curriculum'},
            'params': {'stages': saved, 'required_windows': 2}}}})['curricula'][0]
        self.assertEqual(course['metric_tag'], 'Curriculum/recovery_teacher/stage')
        self.assertEqual(course['kind'], 'indexed')
        self.assertEqual([s['index'] for s in course['stages']], [1, 2, 3])
        self.assertEqual([s['logged_value'] for s in course['stages']], [0, 1, 2])
        self.assertEqual([s['values'] for s in course['stages']], saved)
        self.assertTrue(all(s['step'] is None and s['nominal_iteration'] is None for s in course['stages']))
        self.assertTrue(all(s['source'] == 'params/effective_config.json' for s in course['stages']))

    def test_unknown_dictionary_course_does_not_assume_stage_semantics(self):
        course = self.describe({'curriculum': {'recovery_teacher': {
            'func': {'callable': 'other_project.recovery_teacher_curriculum'},
            'params': {'stages': [{'duration_iterations': 2000}]}}}})['curricula'][0]
        self.assertEqual(course['metric_tag'], 'Curriculum/recovery_teacher')
        self.assertEqual(course['kind'], 'adaptive')
        self.assertEqual(course['stages'], [])

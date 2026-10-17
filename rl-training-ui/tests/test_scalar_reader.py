"""CPU event loading matches TensorBoard and stays scoped to the selected run."""
import tempfile
import time
import unittest
from pathlib import Path
from adapters.scalar_reader import create_scalar_reader, NativeScalarReader

try:
    from tensorboard.compat.proto.event_pb2 import Event
    from tensorboard.compat.proto.summary_pb2 import Summary
    from tensorboard.summary.writer.event_file_writer import EventFileWriter
    from tensorboard.backend.event_processing.event_accumulator import EventAccumulator
except ImportError:
    Event = None


@unittest.skipIf(Event is None, 'Uses existing TensorBoard in the shared CPU runtime')
class ScalarReaderTests(unittest.TestCase):
    def test_native_read_parity_nested_isolation_and_incremental_rotation(self):
        with tempfile.TemporaryDirectory(prefix='rl-ui-native-scalars-', dir='/tmp') as directory:
            root = Path(directory)
            def write(path, points):
                writer = EventFileWriter(str(path))
                for step, value in points:
                    writer.add_event(Event(wall_time=1000 + step, step=step,
                        summary=Summary(value=[Summary.Value(tag='Train/mean_reward', simple_value=value),
                                               Summary.Value(tag='Perf/collection_time', simple_value=.5),
                                               Summary.Value(tag='Perf/learning_time', simple_value=.25)])))
                writer.flush()
                writer.close()
            write(root, [(0, 1.25), (1, 2.5), (2, 3.75)])
            write(root / 'nested-evaluation', [(200, 9999)])
            reader = create_scalar_reader(root)
            try:
                self.assertIsInstance(reader, NativeScalarReader)
                def loaded(step):
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline:
                        reader.Reload()
                        if 'Train/mean_reward' in reader.Tags()['scalars'] and reader.Scalars('Train/mean_reward')[-1].step == step:
                            return
                        time.sleep(.1)
                    self.fail('Native event loading did not finish within 15 seconds')
                loaded(2)
                original = EventAccumulator(str(root), size_guidance={'scalars':1500})
                original.Reload()
                for tag in original.Tags()['scalars']:
                    expected = original.Scalars(tag)[-1]
                    actual = reader.Scalars(tag)[-1]
                    self.assertEqual((actual.step, actual.value, actual.wall_time),
                                     (expected.step, expected.value, expected.wall_time))
                self.assertEqual([point.value for point in reader.Scalars('Train/mean_reward')], [1.25, 2.5, 3.75])
                write(root, [(3, 5)])
                loaded(3)
                self.assertEqual(reader.Scalars('Train/mean_reward')[-1].value, 5)
                self.assertTrue(all(point.step <= 3 for point in reader.Scalars('Train/mean_reward')))
            finally:
                reader.close()
            self.assertIsNone(reader.ingester)

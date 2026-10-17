"""Use TensorBoard's native loader while retaining the scalar reader interface."""
from pathlib import Path


class NativeScalarReader:
    def __init__(self, directory, binary):
        self.directory = Path(directory)
        self.binary = binary
        self.ingester = None
        self.events = {}

    def Reload(self):
        from tensorboard.data.provider import RunTagFilter
        if self.ingester is None:
            if not any(self.directory.glob('*tfevents*')):
                return self
            from tensorboard.data.server_ingester import SubprocessServerDataIngester
            from tensorboard.util.grpc_util import ChannelCredsType
            self.ingester = SubprocessServerDataIngester(
                self.binary, str(self.directory), reload_interval=5,
                channel_creds_type=ChannelCredsType.LOCAL,
                samples_per_plugin={'scalars': 1500},
                extra_flags=['--host=127.0.0.1', '--checksum'])
            try:
                self.ingester.start()
            except Exception:
                self.close()
                raise
        provider = self.ingester.data_provider
        # Restrict to this directory's root run; never merge nested evaluations.
        latest = provider.read_last_scalars(None, experiment_id='', plugin_name='scalars',
                                            run_tag_filter=RunTagFilter(runs=['.'])).get('.', {})
        self.events = {tag: [point] for tag, point in latest.items()}
        history_tags = [tag for tag in ('Train/mean_reward', 'Perf/collection_time', 'Perf/learning_time')
                        if tag in latest]
        if history_tags:
            history = provider.read_scalars(None, experiment_id='', plugin_name='scalars', downsample=1500,
                run_tag_filter=RunTagFilter(runs=['.'], tags=history_tags)).get('.', {})
            for tag, points in history.items():
                last = latest[tag]
                # Loading continues in the native process: keep this response's
                # history at the same cutoff as its latest metric.
                points = [point for point in points if point.step <= last.step and point.wall_time <= last.wall_time]
                if not points or points[-1] != last:
                    points.append(last)
                self.events[tag] = points
        return self

    def Tags(self):
        return {'scalars': list(self.events)}

    def Scalars(self, tag):
        return self.events[tag]

    def close(self):
        if self.ingester is not None:
            # TensorBoard ties the subprocess lifetime to this owned pipe.
            pipe = getattr(self.ingester, '_stdin_handle', None)
            if pipe is not None:
                pipe.close()
            self.ingester = None


def create_scalar_reader(directory):
    from tensorboard.data.server_ingester import get_server_binary, NoDataServerError
    try:
        binary = get_server_binary()
    except NoDataServerError:
        from tensorboard.backend.event_processing.event_accumulator import EventAccumulator
        return EventAccumulator(str(directory), size_guidance={'scalars': 1500})
    return NativeScalarReader(directory, binary)

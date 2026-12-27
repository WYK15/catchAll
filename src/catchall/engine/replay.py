import time


def replay_flow(master, original):
    error = master.addons.get("clientplayback").check(original)
    if error:
        raise ValueError(error)
    replay = original.copy()
    replay._backup = None
    replay.timestamp_created = time.time()
    replay.request.timestamp_start = replay.request.timestamp_end = replay.timestamp_created
    replay.response = replay.error = None
    master.commands.call("replay.client", [replay])
    return replay.id

"""Editor-independent level data for gameplay unit tests."""
def empty_level():
    data = {key:[] for key in ('floor','platforms','one_way','sources','moving','disappearing',
                               'jump_platforms','sections','tile_layers','electric')}
    data.update(size=[960,540],exit=None,checkpoints=[{'spawn':[100,180],'terminal':None}])
    data['visuals'] = {key:[] for key in ('platforms','one_way','moving','disappearing','jump_platforms')}
    return data

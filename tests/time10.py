"""Synthetic same-day correction, adoption, time labels and ordering."""
from testflow import *
from bathyassist_qgis import survey_time as st, datum, domain, profiles
from bathyassist_qgis.engine import core
from unittest.mock import patch
from qgis.core import QgsLayoutItemLabel
from matplotlib.backends.backend_agg import FigureCanvasAgg

with tempfile.TemporaryDirectory() as folder, patch.object(st, 'enabled', return_value=False):
    tmp=Path(folder)
    for namespace in ("RiverXS_", "BathyAssist_"):
        old_dir=tmp/(namespace+"protected")
        old_dir.mkdir()
        (old_dir/"manifest.json").write_text("{}")
        child=old_dir/"child"
        child.mkdir()
        try:
            w.validate(child)
        except ValueError:
            pass
        else:
            raise AssertionError("Output root within result directory")
    imported=[l.input_layer(*w.ingest(tmp,f,'raw','+09:00')) for f in raw]
    assert '09:00–09:10' in imported[0].name() and '09:20–09:30' in imported[1].name()
    data=w.run(tmp,'correct',raw,water=water,datum='TEST',evidence='synthetic')
    pts=l.attach(*data)
    inputs=[l.source(v) for v in pts]
    a,b=data[1]['surveys']
    print(a['local'],b['local'],flush=True)
    assert st.ordered(a,b) and not st.ordered(b,a)
    assert not datum.check(inputs,'area','confirmed',True)[1]
    assert datum.check(inputs[::-1],'area','confirmed',True)[1]
    for change in [dict(local=[]),dict(missing_time=1),dict(local=a['local']),
                   dict(local=[a['local'][1],b['local'][1]])]:
        assert not st.ordered(a,dict(b,**change))
    corrected=[v[0] for v in inputs]
    root,m=w.run(tmp,'area',corrected,opt=sf.Options(),origin=None,datum='TEST',evidence='synthetic')
    review=domain.inspect(root,m)[1]
    final=domain.adopt(root,review)
    print(review,final[1]['area']['selected_summary'],flush=True)
    assert review['area_m2']==385
    layers=l.attach(*final)
    dest,layout=l.figures(layers[-2],dpi=120)
    titles=' '.join(i.text() for i in layout.items() if isinstance(i,QgsLayoutItemLabel))
    assert all(t in titles for t in ('09:00–09:10','09:20–09:30'))
    assert next(dest.glob('*.pdf')).stat().st_size>1000
    spec=json.loads(Path('synthetic06.json').read_text())
    model=profiles.calculate(paths,[a['date'],b['date']],'TEST',spec['origin'],
          [core.Section(**spec['section'])],core.Settings(**spec['settings']),'area',spec['outer'],spec['holes'])
    model.context['survey_times']=[a,b]
    fig=profiles.figure(model,0)
    FigureCanvasAgg(fig).draw()
    assert all(t in fig.texts[0].get_text() for t in ('09:00–09:10','09:20–09:30'))
    assert fig.legends[0].get_window_extent().x1 <= fig.bbox.x1
    old=w.run(tmp,'demo',paths,**opts)
    vectors=l.attach(*old)
    user=vectors[0]
    user.setName('custom')
    saved=[v.id() for v in vectors]
    with patch.object(st,'enabled',side_effect=lambda k:k=='layer'):
        st.refresh()
        assert ':' in vectors[1].name() and user.name()=='custom'
        assert ':' not in st.labels(old[1]['surveys'])[0]
    st.refresh()
    assert ':' not in vectors[1].name() and saved==[v.id() for v in vectors]
    for v, row in zip(pts,[a,b]):
        v.removeCustomProperty('bathyassist/timeLabel')
        v.setName(row['date']+' points '+row['survey_id'][:5])
    st.register_previous()
    st.refresh()
    assert '09:20–09:30' in pts[1].name()
    for field,value in [('deposit_m3',43.361039),('erosion_m3',26.016623),('net_m3',17.344416)]:
        assert abs(final[1]['area']['selected_summary'][field]-value)<1e-5
    pr.clear()
    print('Survey time labels, same-day adoption and order safeguards OK')

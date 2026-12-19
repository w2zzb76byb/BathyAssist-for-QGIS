from pathlib import Path
from qgis.core import *
import tempfile,json,sys
app=QgsApplication([],False);app.initQgis()
from bathyassist_qgis import workflow as w,layers as l
from bathyassist_qgis.engine import surface as sf
pr=QgsProject.instance()
opts=dict(opt=sf.Options(h=.5,edge=3,radius=1.5),origin=[10.,-150.],datum='SYNTHETIC_DATUM')
paths=[Path('demo')/('area_'+k+'.csv') for k in ('before','after')]
raw=sorted(Path('samples').glob('*.csv'))
water=Path('samples/water_level.xlsx')
def test(root):
    out,m=w.run(root,'demo',paths,**opts)
    ls=l.attach(out,m);print('layers',len(ls))
    for layer in ls:print(l.role(layer),l.binding(layer)[2])
    print(l.figures(ls[-1],dpi=160))
    d,c=w.run(root,'correct',raw,water=water)
    points=l.attach(d,c)
    print([l.source(i)[0].name for i in points])
    pr.clear()
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:test(Path(tmp))

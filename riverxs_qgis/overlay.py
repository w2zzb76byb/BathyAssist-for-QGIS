"""Order only RiverXS overlays. Preserve unrelated sibling order and visibility."""
from qgis.core import QgsProject
import json

def priority(l):
    if not l:return 9
    kind=l.customProperty('riverxs/kind','')
    if kind=='fixed':return 0
    if l.customProperty('riverxs/state')=='candidate':return 1
    return {'outer':2,'candidate_points':3,'track':4}.get(kind,9)

def front():
    tree=QgsProject.instance().layerTreeRoot()
    if tree.hasCustomLayerOrder():
        order=tree.customLayerOrder()
        tree.setCustomLayerOrder(sorted(order,key=priority))
        return
    # Lift the containing branch as a unit only if it is our own group.
    nodes=[n for n in tree.findLayers() if priority(n.layer())<9]
    for n in sorted(nodes,key=lambda t:priority(t.layer()),reverse=True):
        if n.parent()!=tree:continue
        if tree.children()[0]!=n:
            tree.insertChildNode(0,n.clone());tree.removeChildNode(n)

def add(l):
    p=QgsProject.instance()
    p.addMapLayer(l,False)
    p.layerTreeRoot().insertLayer(0,l)
    front()

def retire(pairs,candidates):
    tree=QgsProject.instance().layerTreeRoot()
    chosen={(l.id(),f.id()) for l,f in pairs}
    ids=set()
    def visit(obj):
        if isinstance(obj,dict):
            if obj.get('candidate_uuid'):ids.add(obj['candidate_uuid'])
            for v in obj.values():visit(v)
        elif isinstance(obj,list):
            for v in obj:visit(v)
    for _,f in pairs:visit(json.loads(f['details'] or '{}'))
    for l in candidates:
        if not l.featureCount():continue
        rows=list(l.getFeatures())
        try:
            used=[(l.id(),f.id()) in chosen or json.loads(f['details'] or '{}').get('candidate_uuid') in ids for f in rows]
        except (TypeError,ValueError):continue
        n=tree.findLayer(l.id())
        if not n or not all(used):continue
        l.removeSelection()
        if n.itemVisibilityChecked():
            if not n.customProperty('riverxs/previous05',''):n.setCustomProperty('riverxs/previous05','on')
            n.setItemVisibilityChecked(False)


def style_boundary(layer, exclusion=False):
    """Use a line-only polygon symbol so a selected analysis ring stays hollow."""
    from qgis.core import QgsFillSymbol, QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer
    line = QgsSimpleLineSymbolLayer.create({
        'line_style': 'dash' if exclusion else 'solid',
        'line_width': '0.48', 'line_color': '#cb3152' if exclusion else '#165489',
    })
    symbol = QgsFillSymbol()
    symbol.changeSymbolLayer(0, line)
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    layer.setOpacity(1.0)
    layer.setCustomProperty('riverxs/boundary_outline', 1)
    layer.triggerRepaint()


def upgrade_boundary(layer, exclusion=False):
    # Only migrate the original RiverXS default (38% opacity) on use.
    if (layer is not None and layer.customProperty('riverxs/kind', '') == 'outer'
            and not layer.customProperty('riverxs/boundary_outline', 0)
            and abs(layer.opacity() - .38) < 1e-6
            and layer.renderer() and layer.renderer().type() == 'singleSymbol'
            and layer.renderer().symbol().symbolLayerCount() == 1
            and layer.renderer().symbol().symbolLayer(0).layerType() == 'SimpleFill'):
        style_boundary(layer, exclusion)

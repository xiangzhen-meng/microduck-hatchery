"""Read authoritative corridor snapshots and draw visual-only scene decorations."""
import numpy as np


def corridor_state(snapshot):
    raw=snapshot.get('corridor') if snapshot else None
    if not raw:return None
    scalar=lambda key:float(np.asarray(raw[key]).reshape(-1)[0])
    origin=np.asarray(raw['origin'],dtype=float).reshape(2)
    direction=np.asarray(raw['direction_w'],dtype=float).reshape(2)
    position=np.asarray(raw['position'],dtype=float).reshape(3)
    counter=int(scalar('command_counter'))
    current=int(scalar('current_command_counter'))
    active=bool(scalar('active')) and counter==current
    finite=np.isfinite(np.concatenate((origin,direction,position))).all()
    active=bool(active and finite and np.linalg.norm(direction)>.5)
    half_width=float(raw['half_width_m'])
    delta=position[:2]-origin
    signed=float(direction[0]*delta[1]-direction[1]*delta[0]) if active else None
    distance=abs(signed) if signed is not None else None
    return dict(active=active,command_counter=current,anchor_command_counter=counter,
        origin=origin.tolist(),direction_w=direction.tolist(),position=position.tolist(),
        half_width_m=half_width,ground_z=float(raw.get('ground_z',0.)),
        signed_offset_m=signed,abs_offset_m=distance,
        excess_m=max(distance-half_width,0.) if active else None,
        outside=distance>half_width if active else None,
        penalty_per_s=float(raw['weight'])*scalar('cost') if active else None,
        notice=('同一 command 内固定；青线为中心，绿线为边界，越界变红。' if active else
                '等待新 command 的首个控制步建立区域。' if current!=counter else '当前未启用纯平移条形区域。'))


def draw_corridor(scene,state,camera_center):
    if not state or not state['active']:return
    import mujoco
    origin=np.array(state['origin']);direction=np.array(state['direction_w'])
    normal=np.array([-direction[1],direction[0]])
    # Only clip the drawn length around the view; the infinite world line's
    # intercept and direction remain those saved by the actual reward term.
    projection=float(np.dot(np.asarray(camera_center)[:2]-origin,direction))
    center=origin+projection*direction
    start=center-3.*direction;end=center+3.*direction
    z=state['ground_z']+.006
    edge=(1.,.16,.10,1.) if state['outside'] else (.15,.95,.35,1.)
    def line(a,b,color,width):
        if scene.ngeom>=scene.maxgeom:return
        geom=scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(geom,mujoco.mjtGeom.mjGEOM_CAPSULE,np.zeros(3),np.zeros(3),np.eye(3).ravel(),np.asarray(color,dtype=np.float32))
        mujoco.mjv_connector(geom,mujoco.mjtGeom.mjGEOM_CAPSULE,width,np.r_[a,z],np.r_[b,z])
        scene.ngeom+=1
    line(start,end,(.05,.8,1.,1.),.0015)
    for sign in (-1.,1.):
        offset=sign*state['half_width_m']*normal
        line(start+offset,end+offset,edge,.002)
    position=np.asarray(state['position'])[:2]
    foot=position-state['signed_offset_m']*normal
    if np.linalg.norm(position-foot)>1e-6:
        line(foot,position,edge,.0015)

"""Render orthographic silhouettes and a shaded isometric from actual STL triangles."""
import argparse
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .mesh import read_triangles


def _shade_isometric(image,xy,depth,shade,box):
    """Per-pixel depth buffer, so large faces never paint over nearer geometry."""
    x0,y0,x1,y1=box
    w,h=x1-x0,y1-y0
    zbuf=np.full((h,w),-np.inf)
    colour=np.zeros((h,w))
    local=xy-np.array([x0,y0])
    for tri,z,s in zip(local,depth,shade):
        lo=np.floor(tri.min(axis=0)).astype(int);hi=np.ceil(tri.max(axis=0)).astype(int)
        lo=np.maximum(lo,0);hi=np.minimum(hi,[w-1,h-1])
        if lo[0]>hi[0] or lo[1]>hi[1]:continue
        gx,gy=np.meshgrid(np.arange(lo[0],hi[0]+1)+.5,np.arange(lo[1],hi[1]+1)+.5)
        (ax,ay),(bx,by),(cx,cy)=tri
        area=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
        if abs(area)<1e-12:continue
        w0=((bx-gx)*(cy-gy)-(by-gy)*(cx-gx))/area
        w1=((cx-gx)*(ay-gy)-(cy-gy)*(ax-gx))/area
        w2=1-w0-w1
        inside=(w0>=-1e-9)&(w1>=-1e-9)&(w2>=-1e-9)
        zz=w0*z[0]+w1*z[1]+w2*z[2]
        region=zbuf[lo[1]:hi[1]+1,lo[0]:hi[0]+1]
        nearer=inside&(zz>region)
        region[nearer]=zz[nearer]
        colour[lo[1]:hi[1]+1,lo[0]:hi[0]+1][nearer]=s
    covered=np.isfinite(zbuf)
    rgb=np.full((h,w,3),255,dtype=np.uint8)
    rgb[covered]=(colour[covered][:,None]*np.array([150,125,215])).astype(np.uint8)
    image.paste(Image.fromarray(rgb),(x0,y0))


def render_stl_views(path, output, label='CURRENT GENERATED CAD — compare with source drawing'):
    triangles=np.asarray(read_triangles(path))
    image=Image.new('RGB',(1500,1100),'#f7f8fb')
    draw=ImageDraw.Draw(image)
    try:
        font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',24)
        small=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',19)
    except OSError:
        font=ImageFont.load_default(size=24)
        small=ImageFont.load_default(size=19)
    draw.text((35,20),label,fill='#202735',font=font)
    draw.text((35,58),'Actual exported CAD mesh · X width / Y length / Z height · all dimensions in mm',fill='#4c5668',font=small)
    transforms=[np.array([[1,0,0],[0,1,0],[0,0,1]]),
                np.array([[0,-1,0],[0,0,1],[-1,0,0]]),
                np.array([[1,0,0],[0,0,1],[0,1,0]])]
    right=np.array([1,-1,0])/np.sqrt(2)
    up=np.array([-.4,-.4,1]);up/=np.linalg.norm(up)
    depth=np.cross(up,right)
    transforms.append(np.array([right,up,depth]))
    names=['TOP (front +Y upward)','RIGHT SIDE (front +Y left)','FRONT (looking from +Y)','ISOMETRIC (front +Y visible)']
    for i,(transform,name) in enumerate(zip(transforms,names)):
        left,top=30+750*(i%2),100+490*(i//2)
        draw.rounded_rectangle((left,top,left+710,top+465),radius=10,fill='white',outline='#cbd1dd',width=2)
        draw.text((left+20,top+15),name,fill='#202735',font=font)
        points=triangles@transform.T
        bounds=np.array([points[:,:,:2].min(axis=(0,1)),points[:,:,:2].max(axis=(0,1))])
        scale=min(640/(bounds[1,0]-bounds[0,0]),365/(bounds[1,1]-bounds[0,1]))
        center=bounds.mean(axis=0)
        xy=(points[:,:,:2]-center)*np.array([scale,-scale])+np.array([left+355,top+250])
        if i==3:
            normals=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
            normals/=np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-12)
            shade=np.clip(.55+.45*(normals@np.array([.3,.3,.9])),.2,1)
            _shade_isometric(image,xy,points[:,:,2],shade,(left+12,top+50,left+698,top+453))
        else:
            for tri in xy:
                draw.polygon([tuple(p) for p in tri],fill='#ac9ad7')
        dims=bounds[1]-bounds[0]
        if i<3:draw.text((left+20,top+430),f'Projected envelope: {dims[0]:.2f} × {dims[1]:.2f} mm',fill='#4c5668',font=small)
    output.parent.mkdir(parents=True,exist_ok=True)
    image.save(output)


def view_axes(azimuth_deg, elevation_deg):
    """Screen right, screen up and toward-viewer unit vectors. Azimuth 0 = viewer on the -Y side
    (drafting FRONT), 90 = viewer at +X (RIGHT SIDE); elevation 90 = from above (TOP, +Y up)."""
    a,e=np.radians(azimuth_deg),np.radians(elevation_deg)
    toward=np.array([np.sin(a)*np.cos(e),-np.cos(a)*np.cos(e),np.sin(e)])
    right=np.array([np.cos(a),np.sin(a),0.])
    return right,np.cross(toward,right),toward


def render_view(path, azimuth_deg, elevation_deg, size=800):
    """One shaded view of the actual STL from any angle (orthographic), as a PIL image."""
    triangles=np.asarray(read_triangles(path))
    right,up,toward=view_axes(azimuth_deg,elevation_deg)
    points=triangles@np.array([right,up,toward]).T
    bounds=np.array([points[:,:,:2].min(axis=(0,1)),points[:,:,:2].max(axis=(0,1))])
    scale=(size-80)/max(float((bounds[1]-bounds[0]).max()),1e-9)
    xy=(points[:,:,:2]-bounds.mean(axis=0))*np.array([scale,-scale])+np.array([size/2,size/2+20])
    normals=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    normals/=np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-12)
    light=toward*.8+up*.45+right*.25
    shade=np.clip(.3+.7*np.abs(normals@(light/np.linalg.norm(light))),.2,1)
    image=Image.new('RGB',(size,size),'white')
    _shade_isometric(image,xy,points[:,:,2],shade,(0,40,size,size))
    draw=ImageDraw.Draw(image)
    name=lambda v:' '.join(f'{c:+.2f}{n}' for c,n in zip(v,'XYZ') if abs(c)>.005)
    draw.text((10,8),f'Azimuth {azimuth_deg:g}°, elevation {elevation_deg:g}° · right = {name(right)} · up = {name(up)}',fill='#202735')
    draw.text((10,24),'Actual exported CAD mesh, orthographic, not to drawing scale',fill='#4c5668')
    return image


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stl',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--label',default='CAD shape review')
    args=parser.parse_args()
    render_stl_views(args.stl,args.output,args.label)

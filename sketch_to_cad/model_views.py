"""Render orthographic silhouettes and a shaded isometric from actual STL triangles."""
import argparse
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .mesh import read_triangles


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
        order=np.argsort(points[:,:,2].mean(axis=1))
        normals=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
        normals/=np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-12)
        shade=np.clip(.55+.45*(normals@np.array([.3,.3,.9])),.2,1)
        for j in order:
            color=tuple(int(c*shade[j]) for c in (150,125,215)) if i==3 else '#ac9ad7'
            draw.polygon([tuple(p) for p in xy[j]],fill=color)
        dims=bounds[1]-bounds[0]
        if i<3:draw.text((left+20,top+430),f'Projected envelope: {dims[0]:.2f} × {dims[1]:.2f} mm',fill='#4c5668',font=small)
    output.parent.mkdir(parents=True,exist_ok=True)
    image.save(output)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stl',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--label',default='CAD shape review')
    args=parser.parse_args()
    render_stl_views(args.stl,args.output,args.label)

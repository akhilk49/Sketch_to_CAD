"""CAD-viewer style renders (smooth Phong shading, sharp-edge lines) of an STL with VTK, next to the
sheet's views. Usage: python vtk_render.py model.stl sheet.png out.png"""
import sys
import vtk
from vtk.util.numpy_support import vtk_to_numpy
from PIL import Image, ImageDraw

VIEWS = [("A from -Y", (0, -1, 0), (365, 680, 610, 1010)), ("B from +X", (1, 0, 0), (755, 680, 1010, 1010)),
         ("C from +Y", (0, 1, 0), (1215, 680, 1415, 1010)), ("D from -X", (-1, 0, 0), (1600, 680, 1860, 1010)),
         ("iso", (-0.75, -0.55, 0.45), (980, 290, 1230, 640))]


def render(stl, eye_dir, size=420):
    reader = vtk.vtkSTLReader(); reader.SetFileName(stl)
    clean = vtk.vtkCleanPolyData(); clean.SetInputConnection(reader.GetOutputPort())
    normals = vtk.vtkPolyDataNormals(); normals.SetInputConnection(clean.GetOutputPort())
    normals.SetFeatureAngle(35); normals.SplittingOn(); normals.ConsistencyOn()
    mapper = vtk.vtkPolyDataMapper(); mapper.SetInputConnection(normals.GetOutputPort())
    actor = vtk.vtkActor(); actor.SetMapper(mapper)
    pr = actor.GetProperty(); pr.SetColor(0.82, 0.83, 0.88); pr.SetInterpolationToPhong()
    pr.SetSpecular(0.35); pr.SetSpecularPower(40); pr.SetDiffuse(0.8); pr.SetAmbient(0.15)
    edges = vtk.vtkFeatureEdges(); edges.SetInputConnection(clean.GetOutputPort())
    edges.BoundaryEdgesOff(); edges.ManifoldEdgesOff(); edges.NonManifoldEdgesOff(); edges.FeatureEdgesOn(); edges.SetFeatureAngle(35)
    em = vtk.vtkPolyDataMapper(); em.SetInputConnection(edges.GetOutputPort()); em.ScalarVisibilityOff()
    ea = vtk.vtkActor(); ea.SetMapper(em); ea.GetProperty().SetColor(0.15, 0.15, 0.2); ea.GetProperty().SetLineWidth(1.2)
    ren = vtk.vtkRenderer(); ren.AddActor(actor); ren.AddActor(ea); ren.SetBackground(1, 1, 1)
    win = vtk.vtkRenderWindow(); win.SetOffScreenRendering(1); win.AddRenderer(ren); win.SetSize(size, size)
    cam = ren.GetActiveCamera(); cam.ParallelProjectionOn()
    b = reader.GetOutput(); reader.Update(); bb = reader.GetOutput().GetBounds()
    c = [(bb[0] + bb[1]) / 2, (bb[2] + bb[3]) / 2, (bb[4] + bb[5]) / 2]
    cam.SetFocalPoint(*c); cam.SetPosition(*(c[i] + 100 * eye_dir[i] for i in range(3))); cam.SetViewUp(0, 0, 1)
    ren.ResetCamera(); cam.SetParallelScale(cam.GetParallelScale() * 0.9)
    light = vtk.vtkLight(); light.SetLightTypeToCameraLight(); light.SetPosition(0.6, 1.0, 1.0); ren.AddLight(light)
    win.Render()
    grab = vtk.vtkWindowToImageFilter(); grab.SetInput(win); grab.Update()
    img = grab.GetOutput(); w, h, _ = img.GetDimensions()
    arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(h, w, -1)[::-1, :, :3]
    return Image.fromarray(arr)


if __name__ == "__main__":
    stl, sheet_path, out = sys.argv[1:4]
    sheet = Image.open(sheet_path).convert("RGB"); size = 420
    img = Image.new("RGB", (len(VIEWS) * (size + 10), 2 * size + 40), "white"); g = ImageDraw.Draw(img)
    for k, (name, eye, box) in enumerate(VIEWS):
        c = sheet.crop(box); c.thumbnail((size, size)); img.paste(c, (k * (size + 10), 20))
        img.paste(render(stl, eye, size), (k * (size + 10), size + 35))
        g.text((k * (size + 10) + 4, 4), "SHEET " + name, fill="black"); g.text((k * (size + 10) + 4, size + 22), "MODEL " + name, fill="black")
    img.save(out)

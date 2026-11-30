"""Explicit engineering proposal, never presented as vision extraction."""
from pathlib import Path
from .ir import parse_spec
from .interpretation import Interpretation, Evidence, ReviewItem


class MouseLoftProposal:
    def interpret(self, drawing):
        root = Path(__file__).resolve().parents[1]
        spec = parse_spec((root / "examples/lofts/mouse_body_v3.json").read_text(encoding="utf-8"))
        return Interpretation(
            provider="design:mouse_loft",
            summary="DESIGN PROPOSAL: solid mouse outer body, 65 mm wide × 120 mm long × 40 mm high. Eight proposed half-ellipse sections, smooth loft, flat underside. No image interpretation or API call.",
            geometry_ir=spec.model_dump(mode="json"),
            evidence=[Evidence(field_pointer="/sections", source="design_proposal",
                               description="Section dimensions are an engineering proposal, not measurements extracted from the concept image.")],
            assumptions=[
                ReviewItem(item_id="sections", field_pointer="/sections", text="Accept all eight proposed station positions, widths and heights; X is symmetric, front is +Y, underside is Z=0."),
                ReviewItem(item_id="solid", field_pointer="/profile", text="This is a solid outer-body prototype with small flat end caps, not a hollow housing. Wheel, button splits, mounting and wall thickness are omitted."),
                ReviewItem(item_id="interpolation", field_pointer="/interpolation", text="Smooth interpolation between half ellipses defines the proposed shape; envelope and section checks allow 0.02 mm numerical tolerance. This is not a uniquely reconstructed or manufacturing-ready shell.")],
            questions=[])

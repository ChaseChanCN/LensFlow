from io import BytesIO
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from PIL import Image, ImageDraw
from pydantic import ValidationError

from app.schemas.image_edit import AdvancedAdjustments, BrushStroke, parse_edit_parameters
from app.services.advanced_image_pixels import apply_advanced_pixels
from app.services.brush_auto_mask import make_brush_reference
from app.services.brush_mask import brush_correction_sampler, brush_stripe_sampler, rasterize_brush


def test_highlight_glow_spreads_warm_light_and_respects_threshold():
    with Image.new("RGB", (301, 221), (24, 28, 36)) as source:
        draw = ImageDraw.Draw(source)
        draw.ellipse((80, 94, 112, 126), fill=(255, 228, 175))
        draw.ellipse((211, 94, 243, 126), fill=(115, 150, 188))
        with source.copy() as tight, source.copy() as wide, source.copy() as half:
            apply_advanced_pixels(tight, AdvancedAdjustments(glow=100, glow_radius=15))
            apply_advanced_pixels(wide, AdvancedAdjustments(glow=100, glow_radius=78))
            apply_advanced_pixels(half, AdvancedAdjustments(glow=50, glow_radius=78))
            point = (120, 110)
            red, _, blue = wide.getpixel(point)
            assert red > half.getpixel(point)[0] > 24
            assert red - 24 > blue - 36
            assert tight.getpixel(point) == source.getpixel(point)
            assert wide.getpixel((96, 110))[0] == 255
            assert wide.getpixel((250, 110)) == source.getpixel((250, 110))
            assert wide.getpixel((160, 20)) == source.getpixel((160, 20))
        with source.copy() as lower:
            apply_advanced_pixels(
                lower, AdvancedAdjustments(glow=100, glow_radius=78, glow_threshold=40)
            )
            assert lower.getpixel((250, 110))[2] > 36


def test_glow_with_no_emission_or_zero_strength_leaves_pixels_identical():
    with Image.new("RGB", (279, 5), (127, 126, 120)) as dark:
        reference = dark.tobytes()
        apply_advanced_pixels(dark, AdvancedAdjustments(glow=100, glow_radius=100))
        assert dark.tobytes() == reference
        apply_advanced_pixels(dark, AdvancedAdjustments(glow=0, glow_threshold=40, glow_radius=100))
        assert dark.tobytes() == reference


def test_glow_warmth_changes_halo_colors_without_tinting_remote_shadows():
    with Image.new("RGB", (301, 221), (24, 28, 36)) as source:
        ImageDraw.Draw(source).ellipse((80, 94, 112, 126), fill=(244, 244, 244))
        with source.copy() as warm, source.copy() as cool:
            apply_advanced_pixels(
                warm, AdvancedAdjustments(glow=100, glow_radius=78, glow_warmth=75)
            )
            apply_advanced_pixels(
                cool, AdvancedAdjustments(glow=100, glow_radius=78, glow_warmth=-75)
            )
            warm_red, warm_green, warm_blue = warm.getpixel((120, 110))
            cool_red, cool_green, cool_blue = cool.getpixel((120, 110))
            assert warm_red > cool_red and warm_blue < cool_blue
            assert warm_green == cool_green
            assert warm.getpixel((160, 20)) == cool.getpixel((160, 20)) == (24, 28, 36)


def test_brush_mask_stroke_order_local_adjustment_and_scale():
    paint = {
        "mode": "paint",
        "size": 20,
        "feather": 50,
        "flow": 50,
        "points": [{"x": 0.25, "y": 0.5}, {"x": 0.75, "y": 0.5}, {"x": 0.25, "y": 0.5}],
    }
    erase = {
        "mode": "erase",
        "size": 8,
        "feather": 50,
        "flow": 100,
        "points": [{"x": 0.5, "y": 0.5}],
    }
    edit = AdvancedAdjustments.model_validate(
        {"brush_mask": {"strokes": [paint, paint, erase], "exposure_ev": 1, "temperature": 35}}
    )
    mask = edit.brush_masks[0]
    assert (mask.id, mask.name, mask.enabled) == ("brush-1", "画笔 1", True)
    assert mask.amount == 100 and all(stroke.density == 100 for stroke in mask.strokes)
    assert all(stroke.auto_mask is None for stroke in mask.strokes)
    assert "brush_mask" not in edit.model_dump()
    coverage = rasterize_brush(mask.strokes, 803, 403)
    small = brush_stripe_sampler(coverage, 201, 101)(50, 51)
    large = brush_stripe_sampler(coverage, 803, 403)(201, 202)
    assert small[0, 80] == large[0, 321] == pytest.approx(0.75)
    assert small[0, 100] == large[0, 401] == 0
    assert 0 < small[0, 158] < 0.75
    assert small[0, 180] == 0
    with Image.new("RGB", (201, 101), (100, 100, 100)) as image:
        apply_advanced_pixels(image, edit, brush_geometry=(803, 403))
        red, green, blue = image.getpixel((80, 50))
        assert red > green > blue > 100
        assert image.getpixel((100, 50)) == image.getpixel((180, 50)) == (100, 100, 100)


def test_brush_mask_enforces_total_sample_budget():
    stroke = {
        "mode": "paint",
        "size": 12,
        "feather": 60,
        "flow": 100,
        "points": [{"x": 0, "y": 0}] * 256,
    }
    with pytest.raises(ValidationError, match="total point limit"):
        AdvancedAdjustments.model_validate(
            {
                "brush_masks": [
                    {"id": "left", "name": "左侧", "enabled": True, "strokes": [stroke] * 9},
                    {"id": "right", "name": "右侧", "enabled": False, "strokes": [stroke] * 8},
                ]
            }
        )


def test_independent_brush_groups_overlap_and_can_be_disabled():
    def group(identifier, from_x, to_x, exposure, temperature):
        return {
            "id": identifier,
            "name": identifier,
            "enabled": True,
            "exposure_ev": exposure,
            "temperature": temperature,
            "strokes": [
                {
                    "mode": "paint",
                    "size": 20,
                    "feather": 50,
                    "flow": 100,
                    "points": [{"x": from_x, "y": 0.5}, {"x": to_x, "y": 0.5}],
                }
            ],
        }

    left = group("left", 0.22, 0.55, 1, 20)
    right = group("right", 0.45, 0.80, -1, -20)
    edit = AdvancedAdjustments.model_validate({"brush_masks": [left, right]})
    hidden = AdvancedAdjustments.model_validate(
        {"brush_masks": [left, {**right, "enabled": False}]}
    )
    with Image.new("RGB", (100, 60), (100, 100, 100)) as both, both.copy() as only_left:
        apply_advanced_pixels(both, edit)
        apply_advanced_pixels(only_left, hidden)
        assert both.getpixel((33, 30))[0] > 100
        assert both.getpixel((50, 30)) == (100, 100, 100)
        assert both.getpixel((70, 30))[0] < 100
        assert both.getpixel((95, 30)) == (100, 100, 100)
        assert only_left.getpixel((33, 30)) == both.getpixel((33, 30))
        assert only_left.getpixel((50, 30))[0] > 100
        assert only_left.getpixel((70, 30)) == (100, 100, 100)

    with pytest.raises(ValidationError, match="IDs must be unique"):
        AdvancedAdjustments.model_validate({"brush_masks": [left, left]})
    with pytest.raises(ValidationError, match="one brush mask format"):
        AdvancedAdjustments.model_validate(
            {"brush_mask": {"strokes": left["strokes"]}, "brush_masks": [left]}
        )


def test_brush_density_caps_repeated_flow_and_preserves_stronger_coverage():
    paint = BrushStroke.model_validate(
        {
            "mode": "paint",
            "size": 20,
            "feather": 50,
            "flow": 50,
            "density": 40,
            "points": [{"x": 0.5, "y": 0.5}],
        }
    )
    lower = paint.model_copy(update={"density": 25, "flow": 100})
    erase = paint.model_copy(update={"mode": "erase", "density": 100, "flow": 100})

    def center(strokes):
        coverage = rasterize_brush(strokes, 640, 480)
        return brush_stripe_sampler(coverage, 101, 101)(50, 51)[0, 50]

    assert center([paint]) == pytest.approx(0.2)
    assert center([paint] * 3) == pytest.approx(0.35)
    assert center([paint] * 3 + [lower]) == pytest.approx(0.35)
    assert center([paint] * 25) == pytest.approx(0.4)
    assert center([paint, paint, erase, paint]) == pytest.approx(0.2)
    with pytest.raises(ValidationError, match="only applies to paint"):
        BrushStroke.model_validate({**paint.model_dump(), "mode": "erase"})
    with pytest.raises(ValidationError):
        BrushStroke.model_validate({**paint.model_dump(), "density": 0})


def test_brush_amount_scales_only_the_selected_group_correction():
    stroke = {
        "mode": "paint",
        "size": 20,
        "feather": 50,
        "flow": 100,
        "points": [{"x": 0.5, "y": 0.5}],
    }
    base = {"enabled": True, "strokes": [stroke]}
    left = {**base, "id": "left", "name": "左", "exposure_ev": 1.4, "temperature": 45}
    right = {**base, "id": "right", "name": "右", "exposure_ev": -0.6, "temperature": -10}
    for amount, expected in [(100, (0.8, 35)), (50, (0.1, 12.5)), (0, (-0.6, -10))]:
        edit = AdvancedAdjustments.model_validate(
            {"brush_masks": [{**left, "amount": amount}, right]}
        )
        sample = brush_correction_sampler(edit.brush_masks, (640, 480), (101, 101))
        assert sample is not None
        exposure, temperature = sample(50, 51)
        assert (exposure[0, 50], temperature[0, 50]) == pytest.approx(expected)
    with pytest.raises(ValidationError):
        AdvancedAdjustments.model_validate({"brush_masks": [{**left, "amount": 101}]})


def test_auto_brush_restricts_the_stroke_to_connected_original_colors():
    width, height = 320, 200
    rgb = np.full((height, width, 3), [180, 78, 66], dtype=np.uint8)
    rgb[:, 128:176] = [46, 100, 160]
    stroke = BrushStroke.model_validate(
        {
            "mode": "paint",
            "size": 20,
            "feather": 50,
            "flow": 100,
            "auto_mask": 45,
            "points": [{"x": 0.25, "y": 0.5}, {"x": 0.75, "y": 0.5}],
        }
    )
    with Image.fromarray(rgb) as original:
        reference = make_brush_reference(original, original.size)
    coverage = rasterize_brush([stroke], width, height, reference)
    row = brush_stripe_sampler(coverage, width, height)(100, 101)[0]
    assert row[105] == 1
    assert row[153] == row[210] == 0
    manual = rasterize_brush([stroke.model_copy(update={"auto_mask": None})], width, height)
    assert brush_stripe_sampler(manual, width, height)(100, 101)[0, 210] == 1

    edit = AdvancedAdjustments.model_validate(
        {
            "brush_masks": [
                {
                    "id": "auto",
                    "name": "自动蒙版",
                    "enabled": True,
                    "strokes": [stroke.model_dump()],
                    "exposure_ev": 1.2,
                },
            ]
        }
    )
    with Image.new("RGB", (width, height), (128, 128, 128)) as desaturated:
        apply_advanced_pixels(desaturated, edit, brush_reference=reference)
        assert desaturated.getpixel((105, 100))[0] > 128
        assert desaturated.getpixel((153, 100)) == desaturated.getpixel((210, 100)) == (128,) * 3


def test_auto_brush_tolerance_can_include_close_neutral_colors():
    width, height = 80, 40
    rgb = np.full((height, width, 3), 100, dtype=np.uint8)
    rgb[:, 40:] = 130
    with Image.fromarray(rgb) as original:
        reference = make_brush_reference(original, original.size)
    paint = {
        "mode": "paint",
        "size": 20,
        "feather": 50,
        "flow": 100,
        "points": [{"x": 0.25, "y": 0.5}, {"x": 0.75, "y": 0.5}],
    }
    for tolerance, expected in [(5, 0), (70, 1)]:
        stroke = BrushStroke.model_validate({**paint, "auto_mask": tolerance})
        coverage = rasterize_brush([stroke], width, height, reference)
        assert brush_stripe_sampler(coverage, width, height)(20, 21)[0, 52] == expected
    with pytest.raises(ValidationError, match="only applies to paint"):
        BrushStroke.model_validate({**paint, "mode": "erase", "auto_mask": 45})
    with pytest.raises(ValidationError):
        BrushStroke.model_validate({**paint, "auto_mask": 101})


@pytest.mark.parametrize(
    "advanced",
    [
        {"highlights": 101},
        {"sharpening": True},
        {"curves": {"red": [0, 50, 20, 75, 100]}},
        {"curves": {"red": {"points": [{"x": 0.1, "y": 0}, {"x": 1, "y": 1}]}}},
        {
            "curves": {
                "red": {"points": [{"x": 0, "y": 0}, {"x": 0.0001, "y": 0.3}, {"x": 1, "y": 1}]}
            }
        },
        {"mixer": {"ultraviolet": {"hue": 0}}},
        {"grading": {"shadows": {"hue": -1}}},
        {"grading_blending": 101},
        {"grading_balance": -101},
        {"glow": 101},
        {"glow_threshold": 100},
        {"glow_warmth": -101},
        {"brush_mask": {"strokes": []}},
        {
            "brush_mask": {
                "strokes": [
                    {
                        "mode": "paint",
                        "size": 12,
                        "feather": 60,
                        "flow": 100,
                        "points": [{"x": True, "y": 0}],
                    }
                ]
            }
        },
        {
            "luminance_mask": {
                "lower": 61,
                "upper": 61,
                "feather": 50,
                "exposure_ev": 1,
                "temperature": 0,
            }
        },
        {"point_colors": [{"rgb": [128, 129, 130]}]},
        {"point_colors": [{"rgb": [240, 50, 30]}] * 7},
        {"color_range_mask": {"samples": [], "feather": 50, "exposure_ev": 0, "temperature": 0}},
        {
            "linear_mask": {
                "angle": 90,
                "position": 50,
                "feather": 0,
                "exposure_ev": 1,
                "temperature": 0,
            }
        },
    ],
)
def test_rejects_malformed_advanced_parameters(advanced):
    with pytest.raises(ValidationError):
        parse_edit_parameters({"schema_version": 3, "advanced": advanced})


def test_v3_preview_draft_export_and_rendition_share_parameters(client, jpeg_case):
    _, _, order, photo, storage, headers = jpeg_case
    asset = Path(storage.get_path(photo.storage_key))
    source = asset.read_bytes()
    photo_url = f"/api/v1/photos/{photo.id}"
    base = client.post(f"{photo_url}/export", headers=headers, json={"edit": {"schema_version": 2}})
    neutral = client.post(
        f"{photo_url}/export", headers=headers, json={"edit": {"schema_version": 3, "advanced": {}}}
    )
    assert base.status_code == neutral.status_code == 200
    assert base.content == neutral.content

    edit = {
        "schema_version": 3,
        "geometry": {"rotation_quadrants": 1, "flip_horizontal": True},
        "advanced": {
            "highlights": -24,
            "shadows": 32,
            "temperature": 11,
            "curves": {
                "red": [0, 22, 55, 83, 100],
                "blue": {
                    "points": [{"x": 0, "y": 0}, {"x": 0.4137, "y": 0.5652}, {"x": 1, "y": 1}]
                },
            },
            "mixer": {"blue": {"saturation": -22}},
            "point_colors": [{"rgb": [205, 74, 60], "range": 54, "luminance": 22}],
            "color_range_mask": {
                "samples": [[209, 68, 60], [72, 105, 180]],
                "range": 40,
                "feather": 32,
                "exposure_ev": -0.3,
                "temperature": 8,
            },
            "grading": {"shadows": {"hue": 215, "saturation": 20}},
            "grading_blending": 72,
            "grading_balance": -36,
            "linear_mask": {
                "angle": 90,
                "position": 45,
                "feather": 50,
                "exposure_ev": -0.7,
                "temperature": -8,
            },
            "texture": 17,
            "color_noise": 35,
            "color_noise_smoothness": 27,
            "vignette": -25,
            "vignette_midpoint": 44,
            "vignette_feather": 42,
            "vignette_roundness": 15,
            "vignette_highlights": 45,
            "radial_mask": {
                "center_x": 53,
                "center_y": 42,
                "radius_x": 20,
                "radius_y": 39,
                "angle": 17,
                "feather": 52,
                "exposure_ev": 0.4,
                "temperature": 7,
            },
            "luminance_mask": {
                "lower": 66,
                "upper": 95,
                "exposure_ev": -0.3,
                "temperature": 9,
                "feather": 50,
            },
            "grain": 17,
            "grain_size": 38,
            "grain_roughness": 65,
            "sharpening": 29,
            "sharpening_radius": 76,
            "sharpening_masking": 39,
        },
    }
    draft_url = f"{photo_url}/edit-draft"
    pristine = client.get(draft_url, headers=headers).json()
    saved = client.put(
        draft_url,
        headers=headers,
        json={
            "expected_revision": pristine["revision"],
            "expected_source_sha256": pristine["source_sha256"],
            "parameters": edit,
        },
    )
    assert saved.status_code == 200, saved.text
    assert client.get(draft_url, headers=headers).json() == saved.json()
    parameters = saved.json()["parameters"]
    assert parameters["advanced"]["curves"] == edit["advanced"]["curves"]
    preview = client.post(
        f"{photo_url}/preview?max_side=1024", headers=headers, json={"edit": parameters}
    )
    exported = client.post(f"{photo_url}/export", headers=headers, json={"edit": parameters})
    assert preview.status_code == exported.status_code == 200
    assert preview.content == exported.content != base.content
    with Image.open(BytesIO(exported.content)) as rendered:
        assert rendered.size == (606, 517)

    result = client.post(
        f"/api/v1/orders/{order.id}/photos/{photo.id}/renditions",
        headers=headers,
        json={
            "request_id": str(uuid4()),
            "expected_revision": saved.json()["revision"],
            "expected_source_sha256": pristine["source_sha256"],
        },
    )
    assert result.status_code == 202, result.text
    item_url = f"/api/v1/orders/{order.id}/renditions/{result.json()['id']}"
    rendition = client.get(item_url, headers=headers).json()
    assert rendition["state"] == "ready"
    assert rendition["parameters"] == parameters
    assert client.get(f"{item_url}/content", headers=headers).content == exported.content
    assert asset.read_bytes() == source


def test_linear_mask_fades_to_zero_and_edge_aware_detail_ignores_stripe_boundaries():
    mask = AdvancedAdjustments(
        linear_mask={
            "angle": 90,
            "position": 50,
            "feather": 50,
            "exposure_ev": 1,
            "temperature": 0,
        }
    )
    with Image.new("RGB", (200, 300), (100, 100, 100)) as image:
        apply_advanced_pixels(image, mask)
        rgb = np.asarray(image)
        assert rgb[0, 80, 0] > rgb[150, 80, 0] > rgb[299, 80, 0] == 100

    rows = np.tile(np.array([97, 110, 115], dtype=np.uint8), 100)
    # Identical repeating neighborhoods cross both 128-row renderer boundaries.
    source = np.repeat(rows[:, None, None], 5, axis=1).repeat(3, axis=2)
    with Image.fromarray(source) as image:
        apply_advanced_pixels(
            image, AdvancedAdjustments(sharpening=32, clarity=50, luminance_noise=34)
        )
        pixels = np.asarray(image)
        assert np.array_equal(pixels[125:131], pixels[254:260])
        assert not np.array_equal(pixels[125:131], source[125:131])


def test_grain_is_deterministic_and_monochrome():
    edit = AdvancedAdjustments(grain=70, grain_size=63, grain_roughness=56)
    with Image.new("RGB", (210, 260), (121, 121, 121)) as original:
        with original.copy() as first, original.copy() as second:
            apply_advanced_pixels(first, edit)
            apply_advanced_pixels(second, edit)
            pixels = np.asarray(first)
            assert pixels[..., 0].std() > 2
            assert np.array_equal(pixels, np.asarray(second))
            assert np.array_equal(pixels[..., 0], pixels[..., 2])


def test_vignette_highlight_protection_keeps_bright_edges():
    with Image.new("RGB", (180, 200), (236, 236, 236)) as original:
        with original.copy() as darkened, original.copy() as protected:
            apply_advanced_pixels(darkened, AdvancedAdjustments(vignette=-70))
            apply_advanced_pixels(
                protected, AdvancedAdjustments(vignette=-70, vignette_highlights=100)
            )
            assert darkened.getpixel((0, 0))[0] < protected.getpixel((0, 0))[0] < 236
            assert darkened.getpixel((90, 100)) == protected.getpixel((90, 100)) == (236, 236, 236)


def test_radial_mask_inversion_swaps_center_and_edge():
    mask = {
        "center_x": 50,
        "center_y": 50,
        "radius_x": 33,
        "radius_y": 24,
        "angle": 33,
        "feather": 55,
        "exposure_ev": 1,
        "temperature": 0,
    }
    with Image.new("RGB", (180, 200), (100, 100, 100)) as original:
        with original.copy() as inside, original.copy() as outside:
            apply_advanced_pixels(inside, AdvancedAdjustments(radial_mask=mask))
            apply_advanced_pixels(
                outside, AdvancedAdjustments(radial_mask={**mask, "invert": True})
            )
            assert inside.getpixel((90, 100)) == outside.getpixel((0, 0))
            assert outside.getpixel((90, 100)) == inside.getpixel((0, 0)) == (100, 100, 100)
            assert inside.getpixel((90, 100))[0] > 100


def test_point_color_changes_chromatic_neighbors_and_retains_unrelated_pixels():
    rgb = [[210, 55, 60], [210, 60, 55], [55, 60, 210], [128, 128, 128]]
    edit = AdvancedAdjustments(point_colors=[{"rgb": rgb[0], "range": 20, "hue": 60}])
    with Image.fromarray(np.array([rgb], dtype=np.uint8)) as image:
        apply_advanced_pixels(image, edit)
        pixels = np.asarray(image)[0]
        assert pixels[0, 1] > 100
        assert pixels[1, 1] > 100
        assert np.array_equal(pixels[2:], rgb[2:])


def test_luminance_mask_restricts_adjustment_and_inverts():
    settings = {"lower": 50, "upper": 70, "feather": 10, "exposure_ev": 1, "temperature": 0}
    data = np.repeat(np.array([32, 127, 210], dtype=np.uint8)[None, :, None], 3, axis=2)
    with Image.fromarray(data) as source, source.copy() as band, source.copy() as inverse:
        apply_advanced_pixels(band, AdvancedAdjustments(luminance_mask=settings))
        apply_advanced_pixels(
            inverse, AdvancedAdjustments(luminance_mask={**settings, "invert": True})
        )
        selected, excluded = np.asarray(band)[0, :, 0], np.asarray(inverse)[0, :, 0]
        assert selected[0] == 32 and selected[1] > 127 and selected[2] == 210
        assert excluded[0] > 32 and excluded[1] == 127 and excluded[2] > 210


def test_color_range_mask_matches_multiple_samples_and_inverts():
    rgb = [[210, 55, 60], [55, 210, 60], [55, 60, 210], [128, 128, 128]]
    mask = {"samples": rgb[:2], "range": 20, "feather": 50, "exposure_ev": 0.5, "temperature": 0}
    with Image.fromarray(np.array([rgb], dtype=np.uint8)) as source:
        with source.copy() as band, source.copy() as inverse:
            apply_advanced_pixels(band, AdvancedAdjustments(color_range_mask=mask))
            apply_advanced_pixels(
                inverse, AdvancedAdjustments(color_range_mask={**mask, "invert": True})
            )
            selected, excluded = np.asarray(band)[0], np.asarray(inverse)[0]
            assert selected[0, 1] > rgb[0][1] and selected[1, 1] > rgb[1][1]
            assert np.array_equal(selected[2:], rgb[2:])
            assert np.array_equal(excluded[:2], rgb[:2])
            assert excluded[2, 1] > rgb[2][1] and excluded[3, 1] > rgb[3][1]


def test_color_grading_blending_and_balance_control_zone_weights():
    def red(blending, balance):
        edit = AdvancedAdjustments(
            grading={"highlights": {"hue": 0, "saturation": 100}},
            grading_blending=blending,
            grading_balance=balance,
        )
        with Image.new("RGB", (1, 1), (128, 128, 128)) as tile:
            apply_advanced_pixels(tile, edit)
            return tile.getpixel((0, 0))[0]

    assert red(85, 0) > red(15, 0)
    assert red(50, 70) > red(50, 0) > red(50, -70)

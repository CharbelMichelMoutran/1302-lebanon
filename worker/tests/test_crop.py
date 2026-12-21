from worker.pipeline.track import box_in_crop, wide_crop_window


def test_box_centred_when_not_clipped():
    # 100x50 box far from the edges, pad 1.5 -> crop is 4x the box, box sits in the middle quarter
    assert wide_crop_window((1080, 1920), [900, 500, 1000, 550], 1.5) == (750, 425, 1150, 625)
    assert box_in_crop((1080, 1920), [900, 500, 1000, 550], 1.5) == [0.375, 0.375, 0.625, 0.625]


def test_box_near_edge_is_clipped_correctly():
    # box touching the left edge: crop can't extend left, so the box starts at 0
    x1, y1, x2, y2 = box_in_crop((1080, 1920), [0, 500, 100, 550], 1.5)
    assert x1 == 0 and abs(x2 - 100 / 250) < 1e-6 and (y1, y2) == (0.375, 0.625)

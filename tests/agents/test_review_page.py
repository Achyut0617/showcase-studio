from showcase.agents.review_page import render_review


def test_review_page_is_local_and_escapes_untrusted_text():
    review = {
        "voice": "silent", "shot_count": 1, "simulated_shot_count": 1, "duration_ms": 2040,
        "chapters": [{"title": "<script>alert(1)</script>", "start_ms": 0, "end_ms": 2040,
                      "shot_count": 1, "simulated_shot_count": 1}],
        "shots": [{"number": 1, "start_ms": 0, "chapter": "<b>Chapter</b>", "kind": "terminal",
                   "text": '<img src="https://example.com"> & text', "simulated": True}],
    }
    page = render_review(review)
    assert '<video controls preload="metadata" src="showcase.mp4">' in page
    assert 'href="showcase.mp4#t=0.000"' in page
    assert "Content-Security-Policy" in page
    assert "<script>" not in page and "<img" not in page and "<b>Chapter" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;img src=&quot;https://example.com&quot;&gt; &amp; text" in page
    assert "not content approval" in page
    assert "Simulated" in page

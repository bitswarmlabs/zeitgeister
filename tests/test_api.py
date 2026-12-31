def ids(client, **params):
    r = client.get("/api/images", query_string={"root": "Photos", **params})
    assert r.status_code == 200
    return [i["relpath"] for i in r.json["images"]]


def test_sort_orders(client):
    assert ids(client, sort="modified", order="desc") == ["b.png", "sub/c.jpg", "a.jpg"]
    assert ids(client, sort="modified", order="asc") == ["a.jpg", "sub/c.jpg", "b.png"]
    assert len(ids(client, sort="added", order="asc")) == 3


def test_rate_favorite_and_filter(client):
    imgs = client.get("/api/images?root=Photos&sort=modified&order=asc").json["images"]
    a = imgs[0]["id"]
    r = client.post(f"/api/images/{a}", json={"favorite": True, "rating": 3})
    assert r.json == {"id": a, "favorite": 1, "rating": 3}
    assert ids(client, favorites="1") == ["a.jpg"]
    assert ids(client, min_rating="4") == []
    assert ids(client, min_rating="3") == ["a.jpg"]


def test_validation(client):
    a = client.get("/api/images?root=Photos").json["images"][0]["id"]
    assert client.post(f"/api/images/{a}", json={"rating": 6}).status_code == 400
    assert client.post(f"/api/images/{a}", json={"rating": "x"}).status_code == 400
    assert client.post(f"/api/images/{a}", json={"favorite": "yes"}).status_code == 400
    assert client.post("/api/images/9999", json={"rating": 1}).status_code == 404
    assert client.get("/api/images?root=Nope").status_code == 404
    assert client.get("/api/images?root=Photos&sort=bogus").status_code == 400
    assert client.get("/api/images?root=Photos&min_rating=abc").status_code == 400


def test_persistence_across_restart(config):
    from zeitgeist.app import create_app

    c1 = create_app(config).test_client()
    a = c1.get("/api/images?root=Photos").json["images"][0]["id"]
    c1.post(f"/api/images/{a}", json={"rating": 5})
    c2 = create_app(config).test_client()
    assert [i["rating"] for i in c2.get("/api/images?root=Photos&min_rating=5").json["images"]] == [5]


def test_serving_images_and_thumbs(client):
    a = client.get("/api/images?root=Photos").json["images"][0]["id"]
    assert client.get(f"/image/{a}").status_code == 200
    t = client.get(f"/thumb/{a}?w=400")
    assert t.status_code == 200
    assert client.get("/image/9999").status_code == 404


def test_config_endpoint_and_index(client):
    cfg = client.get("/api/config").json
    assert cfg["roots"] == [{"name": "Photos", "directories": ["sub"]}]
    assert b"zeitgeist" in client.get("/").data
    assert client.get("/static/app.js").status_code == 200
    assert client.post("/api/rescan").status_code == 200

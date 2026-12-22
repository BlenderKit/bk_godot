"""Tests for the Blendkit main-screen gallery tab."""

import os
import time

from .conftest import make_probe_project, run_editor_probe, run_godot_script


GALLERY_API_CHECKS = r"""extends SceneTree

const Api = preload("res://addons/blendkit/ui/gallery/gallery_api.gd")

var failures := 0

func check(ok: bool, what: String) -> void:
    if not ok:
        failures += 1
        print("CHECK FAILED: " + what)

func files(types: Array) -> Dictionary:
    var result := []
    for t in types:
        result.append({"fileType": t, "downloadUrl": "https://x/" + t})
    return {"assetType": "model", "files": result}

func _initialize():
    # free text is encoded per word and joined with "+", filters follow
    var url := Api.build_search_url("https://blendkit.com", "  old  chair&co ", "model", "furniture", "relevance", true, true, 0, Api.NO_LIMIT, 3, 30, "0.6.1")
    check(url == "https://blendkit.com/api/v1/search/?query=old+chair%26co+asset_type:model+category_subtree:furniture+is_free:true+sexualizedContent:false+last_gltf_godot_upload_isnull:false+order:_score&dict_parameters=1&page_size=30&page=3&addon_version=0.6.1", url)
    # relevance without text falls back to recently uploaded; the root category is skipped
    url = Api.build_search_url("https://blendkit.com", "", "model", "model", "relevance", false, false, 0, Api.NO_LIMIT, 1, 30, "0.6.1")
    check(url.contains("?query=asset_type:model+sexualizedContent:false+order:-last_blend_upload&"), url)
    # model-only filters don't apply to other types
    url = Api.build_search_url("https://blendkit.com", "wood", "material", "", "quality", false, true, 10, 10000, 1, 30, "0.6.1")
    check(url.contains("?query=wood+asset_type:material+order:-quality&"), url)
    # polygon counts apply to models and printables, without the open ends
    url = Api.build_search_url("https://blendkit.com", "", "printable", "", "newest", false, false, 10, 10000, 1, 30, "0.6.1")
    check(url.contains("?query=asset_type:printable+faceCount_gte:10+faceCount_lte:10000+order:-created&"), url)
    url = Api.build_search_url("https://blendkit.com", "", "model", "", "newest", false, false, 1000, Api.NO_LIMIT, 1, 30, "0.6.1")
    check(url.contains("+faceCount_gte:1000+order:") and not url.contains("faceCount_lte"), url)
    url = Api.build_search_url("https://blendkit.com", "", "model", "", "newest", false, false, 0, 10000, 1, 30, "0.6.1")
    check(url.contains("+faceCount_lte:10000+order:") and not url.contains("faceCount_gte"), url)
    # an author shows only their assets
    url = Api.build_search_url("https://blendkit.com", "", "model", "", "newest", false, false, 0, Api.NO_LIMIT, 1, 30, "", "1234")
    check(url.contains("?query=asset_type:model+author_id:1234+sexualizedContent:false+"), url)
    # yes/no flags apply only to their asset types
    var flags := {"procedural": false, "animated": true, "rig": true}
    url = Api.build_search_url("https://blendkit.com", "", "model", "", "newest", false, false, 0, Api.NO_LIMIT, 1, 30, "", "", flags)
    check(url.contains("+procedural:false+animated:true+rig:true+order:"), url)
    url = Api.build_search_url("https://blendkit.com", "", "material", "", "newest", false, false, 0, Api.NO_LIMIT, 1, 30, "", "", flags)
    check(url.contains("?query=asset_type:material+procedural:false+order:"), url)
    url = Api.build_search_url("https://blendkit.com", "", "hdr", "", "newest", false, false, 0, Api.NO_LIMIT, 1, 30, "", "", flags)
    check(url.contains("?query=asset_type:hdr+order:"), url)

    check(Api.polygon_label(0, Api.NO_LIMIT) == "Any", "any")
    check(Api.polygon_label(1000, Api.NO_LIMIT) == "> 1k", "more than")
    check(Api.polygon_label(0, 10000) == "< 10k", "less than")
    check(Api.polygon_label(10, 10000) == "10 - 10k", "range")
    check(Api.polygon_label(1500, 2000000) == "1.5k - 2M", Api.polygon_label(1500, 2000000))
    check(Api.short_count(1234) == "1.234k", Api.short_count(1234))
    check(Api.short_count(950) == "950", "hundreds")
    check(Api.short_count(Api.NO_LIMIT) == "∞", "no limit")
    check(Api.parse_count(" 2.5k ") == 2500, "k")
    check(Api.parse_count("2M") == 2000000, "M")
    check(Api.parse_count("1 500") == 1500, "spaces")
    check(Api.parse_count("abc") == -1 and Api.parse_count("-5") == -1 and Api.parse_count("k") == -1, "invalid")
    check(Api.polygon_position(0) == 0.0 and Api.polygon_position(1000) == 3.0, "stops")
    check(Api.polygon_position(5) == 0.5, "linear to 10")
    check(absf(Api.polygon_position(3162) - 3.5) < 0.001, str(Api.polygon_position(3162)))
    check(Api.polygon_position(Api.NO_LIMIT) == Api.POLYGON_STOPS.size() - 1, "no limit")
    var past := Api.polygon_position(10000000)
    check(past > Api.POLYGON_STOPS.size() - 2 and past < Api.POLYGON_STOPS.size() - 1, "past the last count")
    check(Api.search_order("newest", "x") == "-created", "newest")
    check(Api.search_order("trending", "x") == "-bookmarks_90", "trending ignores text")
    check(Api.search_order("score", "") == "-score", "score")

    var all := files(["blend", "gltf", "gltf_godot", "resolution_0_5K", "resolution_1K", "resolution_2K", "resolution_4K", "thumbnail"])
    check(Api.pick_file_type(all, "gltf_godot", "") == "gltf_godot", "godot glb")
    check(Api.pick_file_type(files(["blend", "gltf", "thumbnail"]), "gltf_godot", "") == "gltf", "gltf fallback")
    check(Api.pick_file_type(all, "blend", "") == "blend", "auto is original")
    check(Api.pick_file_type(all, "blend", "ORIGINAL") == "blend", "original")
    check(Api.pick_file_type(all, "blend", "resolution_2K") == "resolution_2K", "exact resolution")
    check(Api.pick_file_type(files(["blend", "resolution_1K", "resolution_4K"]), "blend", "resolution_2K") == "resolution_1K", "closest resolution")
    check(Api.pick_file_type(files(["zip_file", "thumbnail"]), "gltf_godot", "") == "zip_file", "zip")
    var material := files(["blend", "gltf", "resolution_1K"])
    material.assetType = "material"
    check(Api.pick_file_type(material, "gltf_godot", "resolution_1K") == "resolution_1K", "gltf only for models")
    check(Array(Api.downloadable_file_types(all)) == ["blend", "resolution_4K", "resolution_2K", "resolution_1K", "resolution_0_5K", "gltf_godot", "gltf"], str(Api.downloadable_file_types(all)))

    var uuid := Api.new_uuid4()
    var regex := RegEx.create_from_string("^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
    check(regex.search(uuid) != null, uuid)
    check(Api.new_uuid4() != uuid, "random uuid")

    check(Api.slugify("  Ribbed Leather -- Chair!! ") == "ribbed-leather-chair", Api.slugify("  Ribbed Leather -- Chair!! "))
    var asset := {"name": "Ribbed Leather Manager Chair", "id": "2f7f-id", "assetType": "model", "assetBaseId": "base"}
    check(Api.asset_download_dir("/p/bk_assets", asset) == "/p/bk_assets/models/ribbed-leather-m_2f7f-id", Api.asset_download_dir("/p/bk_assets", asset))
    check(Api.type_download_dir("/p", "brush") == "/p/brushes", "brushes")
    check(Api.web_url("https://blendkit.com", asset) == "https://blendkit.com/asset-gallery-detail/base/", "web url")

    check(Api.task_file_path({"result": {"file_paths": ["/a.glb", "/b.glb"]}}) == "/a.glb", "file_paths")
    check(Api.task_file_path({"result": {"file_path": "/c.glb"}}) == "/c.glb", "file_path")
    check(Api.task_file_path({"result": {"file_paths": ["C:\\bk\\d.glb"]}}) == "C:/bk/d.glb", "Windows path")
    check(Api.task_file_path({"result": null}) == "", "no result")

    var converted = Api.whole_floats_to_ints({"size": 51777067.0, "dim": 1.5, "files": [{"resolution": 0.0}]})
    check(JSON.stringify(converted, "", true) == '{"dim":1.5,"files":[{"resolution":0}],"size":51777067}', JSON.stringify(converted, "", true))

    check(Api.author_name({"author": {"firstName": "Ann", "lastName": "Lee"}}) == "Ann Lee", "author")
    check(Api.cant_download_message({"canDownloadError": {"messages": ["User is anonymous"]}}) == "User is anonymous", "cant download")
    check(Api.cant_download_message({"canDownloadError": true}) == "", "can download")

    # Cached avatars can be PNGs named .jpg; the format comes from the bytes.
    var img := Image.create(4, 2, false, Image.FORMAT_RGBA8)
    var mislabeled := OS.get_temp_dir().path_join("bk_test_png_as.jpg")
    img.save_png(mislabeled)
    var loaded := Api.load_image(mislabeled)
    check(loaded != null and loaded.get_size() == Vector2i(4, 2), "png named .jpg")
    DirAccess.remove_absolute(mislabeled)
    check(Api.load_image("/nonexistent.png") == null, "missing image")
    if failures == 0:
        print("GALLERY_API_CHECKS_PASSED")
    quit(failures)
"""


def test_gallery_api(godot_executable, tmp_path):
    result = run_godot_script(godot_executable, tmp_path, GALLERY_API_CHECKS)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "GALLERY_API_CHECKS_PASSED" in result.stdout, output
    assert "SCRIPT ERROR" not in result.stderr, output


PROJECT_ASSETS_CHECKS = r"""extends SceneTree

const Api = preload("res://addons/blendkit/ui/gallery/gallery_api.gd")
const ProjectAssets = preload("res://addons/blendkit/ui/gallery/project_assets.gd")
const FileOps = preload("res://addons/blendkit/file_ops.gd")

const ID_A := "17982784-2390-4999-83d7-c72ea929f352"
const ID_B := "2f7f0000-0000-4000-8000-000000000001"
const ID_C := "c0000000-0000-4000-8000-00000000000c"
const ID_D := "d0000000-0000-4000-8000-00000000000d"
const ID_E := "e0000000-0000-4000-8000-00000000000e"
const ID_F := "f0000000-0000-4000-8000-00000000000f"
const ID_G := "a1000000-0000-4000-8000-0000000000a1"
const ID_H := "b1000000-0000-4000-8000-0000000000b1"

var failures := 0

func check(ok: bool, what: String) -> void:
    if not ok:
        failures += 1
        print("CHECK FAILED: " + what)

func write(path: String, text: String) -> void:
    DirAccess.make_dir_recursive_absolute(path.get_base_dir())
    FileAccess.open(path, FileAccess.WRITE).store_string(text)

func _initialize():
    var root := OS.get_environment("BK_TEST_DIR")
    var downloads := root.path_join("bk_assets")
    var index_dir := root.path_join("index")

    var url := Api.build_lookup_url("https://blendkit.com", ID_A, "0.6.1")
    check(url == "https://blendkit.com/api/v1/search/?query=asset_id:%s&dict_parameters=1&page_size=1&addon_version=0.6.1" % ID_A, url)

    check(ProjectAssets.folder_asset_id("travel-wooden-ch_" + ID_A) == ID_A, "folder id")
    check(ProjectAssets.folder_asset_id("my-folder") == "", "not an asset folder")
    check(ProjectAssets.placeholder_name("/x/travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb") == "Travel Wooden Chess Set", ProjectAssets.placeholder_name("/x/travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb"))

    # A known asset, an unknown one, and folders that aren't assets.
    var dir_a := downloads.path_join("models/travel-wooden-ch_" + ID_A)
    write(dir_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb"), "glb")
    write(dir_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb.import"), "import")
    # Godot extracts the textures after the .glb, so they're newer.
    write(dir_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90_Board.webp"), "webp")
    var dir_b := downloads.path_join("materials/old-planks_" + ID_B)
    write(dir_b.path_join("old-planks_2K_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.blend"), "blend")
    DirAccess.make_dir_recursive_absolute(downloads.path_join("models/empty_" + ID_B))
    write(downloads.path_join("models/user-stuff/a.glb"), "glb")
    check(ProjectAssets.main_file(dir_a) == dir_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb"), ProjectAssets.main_file(dir_a))

    # Downloaded files by the Client's names, not Godot's or the user's.
    var file_id := "6c02715d-2e81-4a9a-ae57-a961f7d3cc37"
    check(ProjectAssets.download_file_type("/x/tangerines_gltf_godot_%s.glb" % file_id) == "gltf_godot", "gltf_godot")
    check(ProjectAssets.download_file_type("tangerines_gltf_%s.glb" % file_id) == "gltf", "gltf")
    check(ProjectAssets.download_file_type("tangerines_2K_%s.blend" % file_id) == "resolution_2K", "2K")
    check(ProjectAssets.download_file_type("tangerines_0_5K_%s.blend" % file_id) == "resolution_0_5K", "0.5K")
    check(ProjectAssets.download_file_type("tangerines_%s.blend" % file_id) == "blend", "original")
    check(ProjectAssets.download_file_type("tangerines_gltf_godot_%s_Naartjie.webp" % file_id) == "", "extracted texture")
    check(ProjectAssets.download_file_type("tangerines_gltf_%s.glb.import" % file_id) == "", "import file")
    check(ProjectAssets.download_file_type("tangerines_gltf.glb") == "", "no file id")
    var dir_files := downloads.path_join("models/tangerines_" + ID_B)
    write(dir_files.path_join("tangerines_gltf_godot_%s.glb" % file_id), "glb")
    write(dir_files.path_join("tangerines_gltf_godot_%s_Naartjie.webp" % file_id), "webp")
    write(dir_files.path_join("tangerines_2K_%s.blend" % file_id), "blend")
    write(dir_files.path_join("notes.txt"), "mine")
    var found := ProjectAssets.downloaded_files(dir_files)
    check(found == {"gltf_godot": dir_files.path_join("tangerines_gltf_godot_%s.glb" % file_id),
        "resolution_2K": dir_files.path_join("tangerines_2K_%s.blend" % file_id)}, str(found))
    check(ProjectAssets.downloaded_files(root.path_join("nowhere")).is_empty(), "no folder")
    for file in DirAccess.get_files_at(dir_files):
        DirAccess.remove_absolute(dir_files.path_join(file))
    DirAccess.remove_absolute(dir_files)

    var project := ProjectAssets.new(index_dir)
    var thumb := root.path_join("thumb.jpg")
    write(thumb, "jpg")
    project.store({"id": ID_A, "assetBaseId": "base-a", "name": "Travel wooden chess set", "assetType": "model",
        "tags": ["chess", "board"], "isFree": true, "canDownload": true}, thumb)
    check(not project.index.get_value(ID_A, "asset").has("canDownload"), "account fields dropped")
    check(FileAccess.file_exists(project.thumbnail(ID_A)), "thumbnail copied")

    check(project.get_asset(ID_A).name == "Travel wooden chess set", "indexed asset")
    check(project.get_asset(ID_B).is_empty(), "unknown asset")

    var entries := project.scan(downloads)
    check(entries.size() == 2, "two asset folders: %s" % [entries.map(func(e): return e.folder)])

    # Downloads are staged in a hidden folder and moved when complete.
    var staging := Api.staging_path(downloads)
    check(staging == downloads.path_join(".downloads"), staging)
    Api.ensure_staging(downloads)
    check(FileAccess.get_file_as_string(staging.path_join(".gitignore")).contains("\n*\n"), "staging ignored by git")
    check(Api.unstaged_path("/p/bk_assets/.downloads/models/x/a.glb") == "/p/bk_assets/models/x/a.glb", "unstaged")
    check(Api.unstaged_path("C:\\p\\.downloads\\models\\x\\a.glb") == "C:/p/models/x/a.glb", "windows path")
    check(Api.unstaged_path("/p/bk_assets/models/x/a.glb") == "/p/bk_assets/models/x/a.glb", "not staged")
    check(project.scan(downloads).size() == 2, "staging not scanned")

    # Send to Godot downloads go to the folder changed last.
    var staged_a := staging.path_join("models/travel-wooden-ch_" + ID_A)
    write(staged_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb"), "new glb")
    var staged_b := staging.path_join("materials/old-planks_" + ID_B)
    DirAccess.make_dir_recursive_absolute(staged_b)
    var now := int(Time.get_unix_time_from_system())
    var recent := ProjectAssets.recent_download_folder(staging, now - 60)
    check(recent.get("folder") in [staged_a, staged_b], str(recent))
    check(ProjectAssets.recent_download_folder(staging, now + 60).is_empty(), "nothing changed since")
    recent = ProjectAssets.recent_download_folder(staging, now - 60, {staged_b: true})
    check(recent == {"folder": staged_a, "id": ID_A, "asset_type": "model"}, str(recent))

    # A finished download replaces the older copy; .import stays.
    var moved := ProjectAssets.finish_download(staged_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb"))
    check(moved == dir_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb"), moved)
    check(FileAccess.get_file_as_string(moved) == "new glb", "replaced")
    check(FileAccess.file_exists(moved + ".import"), "import kept")
    check(not DirAccess.dir_exists_absolute(staged_a), "staging folder removed")
    check(ProjectAssets.finish_download(staged_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb")) == moved, "moved twice")
    check(not FileAccess.file_exists(moved + ".bk_old"), "older copy deleted")
    check(ProjectAssets.finish_download(staging.path_join("models/gone_" + ID_B + "/gone.glb")) == "", "nothing to move")
    # A new asset gets its folder.
    var staged_c := staging.path_join("models/new-one_" + ID_B)
    write(staged_c.path_join("new-one.glb"), "glb")
    moved = ProjectAssets.finish_download(staged_c.path_join("new-one.glb"))
    check(moved == downloads.path_join("models/new-one_" + ID_B + "/new-one.glb") and FileAccess.file_exists(moved), moved)
    DirAccess.remove_absolute(moved)
    DirAccess.remove_absolute(moved.get_base_dir().path_join(ProjectAssets.MANIFEST_FILE))
    DirAccess.remove_absolute(moved.get_base_dir())

    # Short and Strip names leave out the UUIDs, the manifest has them.
    check(ProjectAssets.renamed_file("chair_gltf_godot_%s.glb" % file_id, "short") == "chair_gltf_godot_6c02715d.glb", ProjectAssets.renamed_file("chair_gltf_godot_%s.glb" % file_id, "short"))
    check(ProjectAssets.renamed_file("chair_0_5K_%s.blend" % file_id, "strip") == "chair_0_5K.blend", "strip resolution")
    check(ProjectAssets.renamed_file("chair_%s.blend" % file_id, "strip") == "chair.blend", "strip original")
    check(ProjectAssets.renamed_file("_gltf_%s.glb" % file_id, "strip") == "asset_gltf.glb", "nameless")
    check(ProjectAssets.renamed_file("chair_gltf_%s.glb" % file_id, "full") == "chair_gltf_%s.glb" % file_id, "full")
    check(ProjectAssets.renamed_file("notes.txt", "strip") == "notes.txt", "not downloaded")
    var models := downloads.path_join("models")
    var chair := {"id": ID_C, "assetBaseId": "base-chair", "name": "Wooden Chair!", "assetType": "model"}
    var staged_chair := staging.path_join("models/wooden-chair_" + ID_C).path_join("wooden-chair_gltf_godot_%s.glb" % file_id)
    write(staged_chair, "v1")
    var chair_file := ProjectAssets.finish_download(staged_chair, "strip", "base-chair")
    check(chair_file == models.path_join("wooden-chair/wooden-chair_gltf_godot.glb"), chair_file)
    var manifest := ProjectAssets.read_manifest(chair_file.get_base_dir())
    check(manifest == {"id": ID_C, "assetBaseId": "base-chair", "files": {"wooden-chair_gltf_godot.glb": "gltf_godot"},
        "versions": {"wooden-chair_gltf_godot.glb": ID_C}}, str(manifest))
    check(ProjectAssets.folder_id(chair_file.get_base_dir()) == ID_C, "id from the manifest")
    check(ProjectAssets.downloaded_files(chair_file.get_base_dir()) == {"gltf_godot": chair_file}, "files from the manifest")
    check(ProjectAssets.asset_folder(downloads, chair) == chair_file.get_base_dir(), ProjectAssets.asset_folder(downloads, chair))
    check(ProjectAssets.finish_download(staged_chair, "strip", "base-chair") == chair_file, "strip moved twice")
    var chair_blend := staging.path_join("models/wooden-chair_" + ID_C).path_join("wooden-chair_2K_%s.blend" % file_id)
    write(chair_blend, "blend v1")
    chair_blend = ProjectAssets.finish_download(chair_blend, "strip", "base-chair")
    check(chair_blend == models.path_join("wooden-chair/wooden-chair_2K.blend"), chair_blend)
    # A newer version replaces the older one in its folder; .import stays.
    write(chair_file + ".import", "import")
    var staged_v2 := staging.path_join("models/wooden-chair_" + ID_D).path_join("wooden-chair_gltf_godot_22222222-2222-4222-8222-222222222222.glb")
    write(staged_v2, "v2")
    check(ProjectAssets.finish_download(staged_v2, "strip", "base-chair") == chair_file, "newer version in place")
    check(FileAccess.get_file_as_string(chair_file) == "v2" and FileAccess.file_exists(chair_file + ".import"), "newer version replaced")
    check(ProjectAssets.folder_id(chair_file.get_base_dir()) == ID_D, "manifest has the newer version")
    check(ProjectAssets.asset_folder(downloads, chair) == "", "older version gone")
    # Files of the older version stay, as that version.
    var chair_files := {"gltf_godot": chair_file, "resolution_2K": chair_blend}
    check(ProjectAssets.downloaded_files(chair_file.get_base_dir()) == chair_files, "all versions")
    check(ProjectAssets.downloaded_files(chair_file.get_base_dir(), ID_D) == {"gltf_godot": chair_file}, "newer version's files")
    check(ProjectAssets.downloaded_files(chair_file.get_base_dir(), ID_C) == {"resolution_2K": chair_blend}, "older version's files")
    check(ProjectAssets.read_manifest(chair_file.get_base_dir()).versions == {"wooden-chair_gltf_godot.glb": ID_D,
        "wooden-chair_2K.blend": ID_C}, str(ProjectAssets.read_manifest(chair_file.get_base_dir())))
    # Another asset by the same name gets a short UUID, of its base id if known.
    var staged_other := staging.path_join("models/wooden-chair_" + ID_E).path_join("wooden-chair_2K_%s.blend" % file_id)
    write(staged_other, "other")
    moved = ProjectAssets.finish_download(staged_other, "strip", "otherbase-1234")
    check(moved == models.path_join("wooden-chair_otherbas/wooden-chair_2K.blend"), moved)
    # A folder without a manifest isn't taken.
    var staged_user := staging.path_join("models/user-stuff_" + ID_F).path_join("user-stuff_gltf_%s.glb" % file_id)
    write(staged_user, "glb")
    moved = ProjectAssets.finish_download(staged_user, "strip")
    check(moved == models.path_join("user-stuff_f0000000/user-stuff_gltf.glb"), moved)
    var staged_short := staging.path_join("models/old-desk-table_" + ID_G).path_join("old-desk-table_2K_%s.blend" % file_id)
    write(staged_short, "blend")
    moved = ProjectAssets.finish_download(staged_short, "short")
    check(moved == models.path_join("old-desk-table_a1000000/old-desk-table_2K_6c02715d.blend"), moved)
    check(ProjectAssets.asset_folder(downloads, {"id": ID_G, "name": "Old desk table", "assetType": "model"}) == moved.get_base_dir(), "short found")
    # A folder downloaded with whole UUIDs keeps them for newer files.
    var staged_full := staging.path_join("models/travel-wooden-ch_" + ID_A).path_join("travel-wooden-chess-set_gltf_godot_33333333-3333-4333-8333-333333333333.glb")
    write(staged_full, "newer file")
    moved = ProjectAssets.finish_download(staged_full, "strip")
    check(moved == dir_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb"), moved)
    check(FileAccess.get_file_as_string(moved) == "newer file", "older file replaced")
    # A converted material replaces the .blend of its resolution, its
    # textures move along, and it gets a uid.
    var rock := downloads.path_join("materials/rock-road")
    write(rock.path_join("rock-road_2K.blend"), "blend")
    write(rock.path_join("rock-road_2K.blend.import"), "import")
    write(rock.path_join("rock-road_4K.blend"), "4K blend")
    write(rock.path_join("textures_2K/kept.jpg"), "kept")
    write(rock.path_join("textures_2K/albedo.jpg"), "old albedo")
    var rock_manifest := ConfigFile.new()
    rock_manifest.set_value("asset", "id", ID_H)
    rock_manifest.set_value("asset", "files", {"rock-road_2K.blend": "resolution_2K", "rock-road_4K.blend": "resolution_4K"})
    rock_manifest.save(rock.path_join(ProjectAssets.MANIFEST_FILE))
    var staged_rock := staging.path_join("materials/rock-road_" + ID_H)
    var tres := '[gd_resource type="StandardMaterial3D" format=3]\n\n[resource]\n'
    write(staged_rock.path_join("rock-road_2K_%s.tres" % file_id), tres)
    write(staged_rock.path_join("textures_2K/albedo.jpg"), "new albedo")
    moved = ProjectAssets.finish_download(staged_rock.path_join("rock-road_2K_%s.tres" % file_id), "strip")
    check(moved == rock.path_join("rock-road_2K.tres"), moved)
    check(not FileAccess.file_exists(rock.path_join("rock-road_2K.blend")), "older .blend deleted")
    check(not FileAccess.file_exists(rock.path_join("rock-road_2K.blend.import")), "its .import deleted")
    check(FileAccess.file_exists(rock.path_join("rock-road_4K.blend")), "other resolution kept")
    check(FileAccess.get_file_as_string(rock.path_join("textures_2K/albedo.jpg")) == "new albedo", "texture replaced")
    check(FileAccess.file_exists(rock.path_join("textures_2K/kept.jpg")), "other texture kept")
    check(not DirAccess.dir_exists_absolute(staged_rock), "staged folder with textures removed")
    check(ProjectAssets.downloaded_files(rock) == {"resolution_2K": moved, "resolution_4K": rock.path_join("rock-road_4K.blend")}, str(ProjectAssets.downloaded_files(rock)))
    # Files of a manifest without versions are of its id; gone ones forgotten.
    check(ProjectAssets.read_manifest(rock).versions == {"rock-road_2K.tres": ID_H, "rock-road_4K.blend": ID_H}, str(ProjectAssets.read_manifest(rock)))
    var header := FileAccess.get_file_as_string(moved).get_slice("\n", 0)
    check(header.begins_with('[gd_resource type="StandardMaterial3D" format=3 uid="uid://') and header.ends_with('"]'), header)
    check(FileAccess.get_file_as_string(moved).ends_with("\n\n[resource]\n"), "rest kept")
    # A newer one keeps that uid, so references to it keep working.
    write(staged_rock.path_join("rock-road_2K_%s.tres" % file_id), tres.replace("[resource]", "[resource]\nroughness = 0.5"))
    check(ProjectAssets.finish_download(staged_rock.path_join("rock-road_2K_%s.tres" % file_id), "strip") == moved, "replaced in place")
    check(FileAccess.get_file_as_string(moved).get_slice("\n", 0) == header, "uid kept")
    check(FileAccess.get_file_as_string(moved).contains("roughness = 0.5"), "newer material")
    # Without a conversion, a .blend doesn't replace the material made before,
    # but does an older .blend.
    var material := FileAccess.get_file_as_string(moved)
    var staged_blend := staged_rock.path_join("rock-road_2K_%s.blend" % file_id)
    write(staged_blend, "unconverted")
    check(ProjectAssets.finish_download(staged_blend, "strip", "", false) == moved, "material kept")
    check(FileAccess.get_file_as_string(moved) == material, "material unchanged")
    check(not FileAccess.file_exists(rock.path_join("rock-road_2K.blend")), "no .blend")
    check(FileAccess.get_file_as_string(rock.path_join("textures_2K/albedo.jpg")) == "new albedo", "textures kept")
    check(not DirAccess.dir_exists_absolute(staged_rock), "unconverted download removed")
    write(staged_rock.path_join("rock-road_4K_%s.blend" % file_id), "newer 4K blend")
    check(ProjectAssets.finish_download(staged_rock.path_join("rock-road_4K_%s.blend" % file_id), "strip", "", false) == rock.path_join("rock-road_4K.blend"), "older .blend replaced")
    check(FileAccess.get_file_as_string(rock.path_join("rock-road_4K.blend")) == "newer 4K blend", "newer .blend")
    # If a texture can't move, nothing does: here a folder is in its way.
    DirAccess.make_dir_recursive_absolute(rock.path_join("textures_2K/normal.jpg"))
    write(staged_rock.path_join("rock-road_2K_%s.tres" % file_id), tres.replace("[resource]", "[resource]\nmetallic = 1.0"))
    write(staged_rock.path_join("textures_2K/albedo.jpg"), "newest albedo")
    write(staged_rock.path_join("textures_2K/normal.jpg"), "normal")
    write(staged_rock.path_join("textures_2K/new.jpg"), "new")
    check(ProjectAssets.finish_download(staged_rock.path_join("rock-road_2K_%s.tres" % file_id), "strip") == "", "move failed")
    check(FileAccess.get_file_as_string(moved) == material, "material restored")
    check(FileAccess.get_file_as_string(rock.path_join("textures_2K/albedo.jpg")) == "new albedo", "texture restored")
    check(not FileAccess.file_exists(rock.path_join("textures_2K/new.jpg")), "new texture moved back")
    check(not FileAccess.file_exists(moved + ".bk_old") and not FileAccess.file_exists(rock.path_join("textures_2K/albedo.jpg.bk_old")), "no backups left")
    check(FileAccess.get_file_as_string(staged_rock.path_join("textures_2K/albedo.jpg")) == "newest albedo", "download left in staging")
    check(FileAccess.file_exists(staged_rock.path_join("rock-road_2K_%s.tres" % file_id)), "material left in staging")
    DirAccess.remove_absolute(rock.path_join("textures_2K/normal.jpg"))
    FileOps.remove_dir(staged_rock)

    # Leftovers are cleared unless kept or still written to.
    var stale := OS.get_environment("BK_STALE_DIR")
    check(DirAccess.dir_exists_absolute(stale), "stale folder prepared")
    check(Api.clear_staging(downloads, {staged_b: true}) == 1, "one stale folder")
    check(not DirAccess.dir_exists_absolute(stale), "stale folder deleted")
    check(DirAccess.dir_exists_absolute(staged_b), "kept folder")
    check(Api.clear_staging(root.path_join("nowhere"), {}) == 0, "no staging")
    var by_id := {}
    for e in entries:
        by_id[e.id] = e
    check(by_id[ID_A].known and by_id[ID_A].asset.name == "Travel wooden chess set", "known asset")
    check(by_id[ID_A].folder == dir_a, by_id[ID_A].folder)
    check(by_id[ID_A].files == {"gltf_godot": dir_a.path_join("travel-wooden-chess-set_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb")}, str(by_id[ID_A].files))
    check(ProjectAssets.matches(by_id[ID_A], "gltf_godot"), "matches file names")
    check(not by_id[ID_B].known and by_id[ID_B].asset.name == "Old Planks" and by_id[ID_B].asset.assetType == "material", str(by_id[ID_B].asset))
    check(ProjectAssets.matches(by_id[ID_A], "CHESS board"), "matches name and tags")
    check(ProjectAssets.matches(by_id[ID_A], ""), "empty query matches")
    check(not ProjectAssets.matches(by_id[ID_A], "chess planks"), "every word must match")
    check(ProjectAssets.matches(by_id[ID_B], "planks material"), "matches placeholder and type")

    # Looked up later; the thumbnail arrives separately.
    project.store({"id": ID_B, "assetBaseId": "base-b", "name": "Old planks", "assetType": "material"})
    check(project.thumbnail(ID_B) == "", "no thumbnail yet")
    check(project.add_thumbnail("base-b", thumb) == PackedStringArray([ID_B]), "thumbnail added")
    check(project.add_thumbnail("base-b", thumb).is_empty(), "thumbnail kept")
    project.store({"id": "later-id", "assetBaseId": "base-later", "name": "Later", "assetType": "model"})
    check(project.add_thumbnail("base-later", thumb) == PackedStringArray(["later-id"]), "thumbnail of an asset stored later")
    check(project.unsaved, "changes not saved yet")
    project.save()

    # The index persists and is read back.
    var reloaded := ProjectAssets.new(index_dir)
    check(reloaded.has(ID_A) and reloaded.has(ID_B), "index saved")
    check(FileAccess.file_exists(reloaded.thumbnail(ID_B)), "thumbnail saved")
    if failures == 0:
        print("PROJECT_ASSETS_CHECKS_PASSED")
    quit(failures)
"""


def test_project_assets(godot_executable, tmp_path):
    # A download the editor closed during, last written to an hour ago.
    stale = tmp_path / "data" / "bk_assets" / ".downloads" / "models" / "old_x"
    stale.mkdir(parents=True)
    (stale / "old.glb").write_text("partial")
    (stale / "textures_2K").mkdir()
    (stale / "textures_2K" / "albedo.jpg").write_text("partial")
    hour_ago = time.time() - 3600
    for path in (stale / "old.glb", stale):
        os.utime(path, (hour_ago, hour_ago))
    # Godot paths use "/" on Windows too; finish_download() returns them so.
    env = {"BK_TEST_DIR": (tmp_path / "data").as_posix(), "BK_STALE_DIR": stale.as_posix()}
    result = run_godot_script(godot_executable, tmp_path, PROJECT_ASSETS_CHECKS, env)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "PROJECT_ASSETS_CHECKS_PASSED" in result.stdout, output
    assert "SCRIPT ERROR" not in result.stderr, output
    # missing type folders are skipped without engine errors
    assert "ERROR" not in result.stderr, output


MAIN_SCREEN_PROBE = r"""
const ID := "17982784-2390-4999-83d7-c72ea929f352"

func check():
    var gallery = find_gallery()
    print("GALLERY_FOUND=%s" % (gallery != null))
    if gallery:
        print("GALLERY_HIDDEN=%s" % (not gallery.is_visible_in_tree()))
        print("GALLERY_HAS_PLUGIN=%s" % (gallery.plugin != null))
        print("GALLERY_ICON=%s" % (gallery.plugin._get_plugin_icon() != null))
        await check_downloads(gallery)

func check_downloads(gallery):
    var badge: Label = gallery._download_badge
    print("BADGE_HIDDEN=%s" % (not badge.visible))
    # A Send to Godot download goes to the staging folder the Client just made.
    var folder: String = gallery.plugin.absolute_download_path.path_join(".downloads/models/wooden-chair_" + ID)
    var file := folder.path_join("wooden-chair_gltf_godot_0e8f0b52-6a51-4c3e-9d2e-6f1d4a7c8b90.glb")
    DirAccess.make_dir_recursive_absolute(folder)
    # A minimal glTF (a .glb may hold JSON), so the editor imports it cleanly.
    FileAccess.open(file, FileAccess.WRITE).store_string('{"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "Chair"}]}')
    # The project view only scans while the Blendkit tab shows it.
    gallery.project_toggle.button_pressed = true
    await get_tree().process_frame
    print("HIDDEN_SCANNED=%s" % (not gallery.project_view._dirty))
    show_gallery()
    await get_tree().process_frame
    print("SHOWN_SCANNED=%s" % (not gallery.project_view._dirty))
    gallery.handle_task({"task_type": "asset_download", "task_id": "web-1", "status": "created", "message": "Starting download"})
    gallery.handle_task({"task_type": "asset_download", "task_id": "web-1", "status": "progress", "progress": 40, "message": "Downloading 1.0MB (40%)"})
    print("WEB_COUNT=%d" % gallery.downloads.active_count())
    print("BADGE=%s %s" % [badge.visible, badge.text])
    print("WEB_ID=%s" % gallery.downloads.web_downloads["web-1"].id)
    # The project view refreshes once at the end of the frame.
    await get_tree().process_frame
    var entries: Array = gallery.project_view.entries
    print("PROJECT_TILES=%s" % [entries.map(func(e): return [e.id, e.asset.name])])
    var item = gallery.project_view.download_items["web-1"]
    print("TILE_TOOLTIP=%s" % item.tooltip_text.replace("\n", "|"))
    # Unfinished tasks are reported every poll; a missing one is gone.
    gallery.downloads.drop_vanished({"web-1": true})
    print("KEPT=%d STAGED=%s" % [gallery.downloads.active_count(), FileAccess.file_exists(file)])
    # Finished, it moves into the project.
    gallery.handle_task({"task_type": "asset_download", "task_id": "web-1", "status": "finished", "result": {"file_path": file}})
    print("FINISHED=%d BADGE_HIDDEN=%s" % [gallery.downloads.active_count(), not badge.visible])
    print("MOVED=%s" % FileAccess.file_exists(gallery.plugin.absolute_download_path.path_join("models/wooden-chair/wooden-chair_gltf_godot.glb")))
    await get_tree().process_frame
    print("PROJECT_TILES=%s" % [gallery.project_view.entries.map(func(e): return [e.id, e.asset.name])])
    gallery.handle_task({"task_type": "asset_download", "task_id": "web-2", "status": "created"})
    await get_tree().process_frame
    print("WEB_NAME=%s" % gallery.project_view.entries[0].asset.name)
    gallery.downloads.drop_vanished({})
    print("DROPPED=%d" % gallery.downloads.active_count())
"""


def test_gallery_main_screen(godot_executable, tmp_path):
    """Enabling the plugin adds the gallery to the editor's main screen."""
    project = make_probe_project(tmp_path / "project", MAIN_SCREEN_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    assert "GALLERY_FOUND=true" in stdout, output
    assert "GALLERY_HIDDEN=true" in stdout, output
    assert "GALLERY_HAS_PLUGIN=true" in stdout, output
    assert "GALLERY_ICON=true" in stdout, output
    assert "BADGE_HIDDEN=true" in stdout, output
    assert "HIDDEN_SCANNED=false" in stdout, output
    assert "SHOWN_SCANNED=true" in stdout, output
    assert "WEB_COUNT=1" in stdout, output
    assert "BADGE=true 1" in stdout, output
    assert "WEB_ID=17982784-2390-4999-83d7-c72ea929f352" in stdout, output
    # the staged download shows only as the download
    assert 'PROJECT_TILES=[["web-1", "Wooden Chair"]]' in stdout, output
    assert "TILE_TOOLTIP=Wooden Chair|Downloading 1.0MB (40%)" in stdout, output
    assert "KEPT=1 STAGED=true" in stdout, output
    assert "FINISHED=0 BADGE_HIDDEN=true" in stdout, output
    # the default Strip names leave out the UUIDs
    assert "MOVED=true" in stdout, output
    assert "WEB_NAME=Send to Godot" in stdout, output
    assert "DROPPED=0" in stdout, output
    assert (
        'PROJECT_TILES=[["17982784-2390-4999-83d7-c72ea929f352", "Wooden Chair"]]'
        in stdout
    ), output
    assert "SCRIPT ERROR" not in stderr, output


DETAILS_PROBE = r"""
const ID := "676596bd-d7fd-47db-a9b5-a4b0e35738e7"
const FILE_ID := "b9d80621-bb1f-4335-894a-18e41438be00"

func items(details) -> Array:
    var result := []
    for i in details.file_option.item_count:
        result.append([details.file_option.get_item_metadata(i), details.file_option.get_item_icon(i) != null])
    return result

func check():
    var gallery = find_gallery()
    var details = gallery.details
    # Outside the project, so the editor doesn't import the fake files.
    var folder := OS.get_user_data_dir().path_join("bk_details_test/tangerines_" + ID)
    DirAccess.make_dir_recursive_absolute(folder)
    for file in ["tangerines_gltf_godot_%s.glb" % FILE_ID, "tangerines_gltf_godot_%s_Naartjie.webp" % FILE_ID,
            "tangerines_2K_%s.blend" % FILE_ID, "notes.txt"]:
        FileAccess.open(folder.path_join(file), FileAccess.WRITE).store_string("x")
    # From the project assets: the index entry has no files to download.
    var asset := {"id": ID, "assetBaseId": "base", "name": "Tangerines", "assetType": "model"}
    details.show_asset(asset, {}, folder)
    print("ITEMS=%s" % [items(details)])
    print("SELECTED=%s BUTTON=%s" % [details.selected_file_type(), details.action_button.text])
    print("NOTE=%s" % details.note_label.text)
    print("TOOLTIP=%s" % details.action_button.tooltip_text)
    details.file_option.select(0)
    details.file_option.item_selected.emit(0)
    print("SELECTED=%s BUTTON=%s" % [details.selected_file_type(), details.action_button.text])
    # Looked up, the other files can be downloaded too.
    var full := asset.duplicate()
    full.canDownload = true
    full.files = ["gltf", "gltf_godot", "blend", "resolution_2K", "resolution_1K"].map(func(t): return {"fileType": t})
    details.update_asset(full)
    print("ITEMS=%s" % [items(details)])
    print("SELECTED=%s" % details.selected_file_type())
    details.file_option.select(3)
    details.file_option.item_selected.emit(3)
    print("SELECTED=%s BUTTON=%s" % [details.selected_file_type(), details.action_button.text])
    # From the search, the files are in the folder it's downloaded to; none yet.
    details.show_asset(full, {})
    print("SEARCH_FOLDER=%s" % details.folder.is_empty())
    print("SEARCH_SELECTED=%s BUTTON=%s" % [details.selected_file_type(), details.action_button.text])
    details.hide()
"""


def test_gallery_details_files(godot_executable, tmp_path):
    """The details list the downloaded files, marked, and show them."""
    project = make_probe_project(
        tmp_path / "project",
        DETAILS_PROBE,
        settings='[blendkit]\n\ndownloads/model_format="gltf_godot"\n',
    )
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = [line for line in stdout.splitlines() if "=" in line]
    # Only the Client's files: no extracted texture, no user file.
    assert 'ITEMS=[["resolution_2K", true], ["gltf_godot", true]]' in lines, output
    assert "SELECTED=gltf_godot BUTTON=Show File" in lines, output
    assert "NOTE=tangerines_gltf_godot_b9d80621-bb1f-4335-894a-18e41438be00.glb" in lines, output
    assert (
        "TOOLTIP=Show the file in the FileSystem dock if Godot imports it, otherwise in the file manager."
    ) in lines, output
    assert "SELECTED=resolution_2K BUTTON=Show File" in lines, output
    assert (
        'ITEMS=[["blend", false], ["resolution_2K", true], ["resolution_1K", false], '
        '["gltf_godot", true], ["gltf", false]]'
    ) in lines, output
    # the lookup keeps the selection
    assert "SELECTED=resolution_2K" in lines, output
    assert "SELECTED=gltf_godot BUTTON=Show File" in lines, output
    assert "SEARCH_FOLDER=true" in lines, output
    assert "SEARCH_SELECTED=gltf_godot BUTTON=Download" in lines, output
    assert "SCRIPT ERROR" not in stderr, output


DETAILS_ACTIONS_PROBE = r"""
const ID := "676596bd-d7fd-47db-a9b5-a4b0e35738e7"
const FILE_ID := "b9d80621-bb1f-4335-894a-18e41438be00"

func select(details, file_type: String):
    for i in details.file_option.item_count:
        if details.file_option.get_item_metadata(i) == file_type:
            details.file_option.select(i)
            details.file_option.item_selected.emit(i)

func state(details) -> String:
    return "%s|%s|%s" % [details.action_button.text, details.action_button.disabled, details.note_label.text]

func check():
    var gallery = find_gallery()
    var details = gallery.details
    var auth = gallery.plugin.auth
    var cancelled := []
    details.cancel_requested.disconnect(gallery.downloads.cancel)
    details.cancel_requested.connect(func(task_id): cancelled.append(task_id))
    var asset := {"id": ID, "assetBaseId": "base", "name": "Tangerines", "assetType": "model",
        "isFree": false, "canDownload": false, "files": [{"fileType": "gltf_godot"}]}
    auth.access_token = ""
    details.show_asset(asset, {})
    print("ANONYMOUS=%s" % state(details))
    print("BADGE=%s|%s" % [details.plan_label.text, details.plan_label.get_theme_stylebox("normal").bg_color.to_html(false)])
    print("PLANS_BUTTON=%s" % details.action_button.get_theme_stylebox("normal").bg_color.to_html(false))
    print("LOGIN=%s|%s" % [details._login_button.visible, details._login_button.text])
    auth.login_pending = true
    details.refresh_download()
    print("LOGIN_PENDING=%s|%s" % [details._login_button.visible, details._login_button.text])
    auth.login_pending = false
    auth.access_token = "token"
    auth.profile = {"hasFreePlan": true}
    details.refresh_download()
    print("FREE_PLAN=%s" % state(details))
    print("LOGGED_IN=%s" % details._login_button.visible)
    auth.profile = {"currentPlanName": "Full Plan"}
    details.refresh_download()
    print("OTHER=%s" % state(details))

    # A download: no cancel before the Client has the task, nor right after.
    asset.canDownload = true
    details.update_asset(asset)
    print("DOWNLOAD=%s" % state(details))
    print("DOWNLOAD_STYLED=%s" % details.action_button.has_theme_stylebox_override("normal"))
    gallery.downloads.gallery_downloads["base"] = {"asset": asset, "task_id": "", "status": "posting", "progress": 0, "message": ""}
    details.refresh_download()
    print("POSTING=%s" % state(details))
    gallery.downloads.gallery_downloads["base"] = {"asset": asset, "task_id": "t1", "status": "progress", "progress": 23, "message": ""}
    details.refresh_download()
    print("PROGRESS=%s" % state(details))
    details.action_button.pressed.emit()
    print("CANCEL_AT_ONCE=%s" % [cancelled])
    details._cancel_since -= details.CANCEL_GUARD_MS
    details.action_button.pressed.emit()
    print("CANCEL_LATER=%s" % [cancelled])
    gallery.downloads.gallery_downloads.erase("base")

    # Downloaded into the project: Show File once the dock lists the file,
    # at once for a .blend the editor doesn't import.
    auth.access_token = ""
    var folder := "res://dl/tangerines_" + ID
    DirAccess.make_dir_recursive_absolute(folder)
    var doc := GLTFDocument.new()
    var gltf := GLTFState.new()
    var node := Node3D.new()
    doc.append_from_scene(node, gltf)
    node.free()
    doc.write_to_filesystem(gltf, ProjectSettings.globalize_path(folder.path_join("tangerines_gltf_godot_%s.glb" % FILE_ID)))
    FileAccess.open(folder.path_join("tangerines_2K_%s.blend" % FILE_ID), FileAccess.WRITE).store_string("x")
    # like a finished download, possibly while the editor scans
    gallery.downloads._scan_download(ProjectSettings.globalize_path(folder.path_join("tangerines_gltf_godot_%s.glb" % FILE_ID)))
    details.show_asset(asset, {}, ProjectSettings.globalize_path(folder))
    select(details, "gltf_godot")
    print("FRESH=%s" % details.action_button.text)
    print("IMPORTED=%s" % await wait_until(func(): return details.action_button.text == "Show File", 20))
    select(details, "resolution_2K")
    print("BLEND=%s" % details.action_button.text)
    # A file of an older version of the asset isn't this version's.
    var glb := "tangerines_gltf_godot_%s.glb" % FILE_ID
    var blend := "tangerines_2K_%s.blend" % FILE_ID
    var manifest := ConfigFile.new()
    manifest.set_value("asset", "id", ID)
    manifest.set_value("asset", "files", {glb: "gltf_godot", blend: "resolution_2K"})
    manifest.set_value("asset", "versions", {glb: ID, blend: "older-version"})
    manifest.save(folder.path_join(".blendkit"))
    asset.files.append({"fileType": "resolution_2K"})
    details.show_asset(asset, {}, ProjectSettings.globalize_path(folder))
    select(details, "resolution_2K")
    print("OLDER_BLEND=%s" % details.action_button.text)
    select(details, "gltf_godot")
    print("NEWER_GLTF=%s" % details.action_button.text)
    details.hide()
    # A newer download replacing an imported file is imported again. The
    # details are closed: the editor rescans when its window gets focus.
    # Godot lists new files in a folder only if its modification time, in
    # seconds, changed since its last scan.
    var efs := EditorInterface.get_resource_filesystem()
    var texture := folder.path_join("texture.png")
    var image := Image.create(2, 2, false, Image.FORMAT_RGB8)
    await get_tree().create_timer(1.1).timeout
    image.save_png(texture)
    gallery.downloads._scan_download(ProjectSettings.globalize_path(texture))
    var indexed := func(): return efs.get_filesystem_path(folder).find_file_index("texture.png") >= 0 and not efs.is_scanning()
    print("TEXTURE_IMPORTED=%s" % await wait_until(indexed, 20))
    await get_tree().create_timer(1.1).timeout # a newer modification time
    var reimported := []
    efs.resources_reimported.connect(func(paths): reimported.append_array(paths))
    image.fill(Color.RED)
    image.save_png(texture)
    gallery.downloads._scan_download(ProjectSettings.globalize_path(texture))
    print("REIMPORTED=%s" % await wait_until(func(): return texture in reimported, 20))
"""


MISSED_FILE_PROBE = r"""
const FileReveal = preload("res://addons/blendkit/ui/file_reveal.gd")
const PATH := "res://missed/folder/fresh.tres"

# Plugins load after the editor listed the project's folders, but before it
# notes their modification times, so its scans for changes miss this folder.
func _init():
    DirAccess.make_dir_recursive_absolute(PATH.get_base_dir())
    FileAccess.open(PATH, FileAccess.WRITE).store_string('[gd_resource type="Resource" format=3]\n\n[resource]\n')

func check():
    print("INDEXED=%s" % await FileReveal.index_file(PATH))
"""


def test_file_added_during_first_scan(godot_executable, tmp_path):
    """A file the editor's first scan missed still gets indexed."""
    project = make_probe_project(tmp_path / "project", MISSED_FILE_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    assert "INDEXED=true" in stdout.splitlines(), output
    assert "SCRIPT ERROR" not in stderr, output


DETAILS_LAYOUT_PROBE = r"""
func show_and_watch(details, asset: Dictionary) -> void:
    details.show_asset(asset, {})
    var first := Rect2i(details.position, details.size)
    for f in 3:
        await get_tree().process_frame
    print("STEADY=%s" % (Rect2i(details.position, details.size) == first))

func check():
    var details = find_gallery().details
    var tags := []
    for i in 30:
        tags.append("tag%d" % i)
    var asset := {"id": "x", "assetBaseId": "base", "name": "A rather long asset title that wraps",
        "assetType": "model", "description": "word ".repeat(400), "tags": tags,
        "author": {"id": 1, "fullName": "Some Author"}}
    await show_and_watch(details, asset)
    print("CAPPED=%s" % (not details.description.fit_content))
    details.hide()
    await get_tree().process_frame
    await show_and_watch(details, {"id": "y", "assetBaseId": "other", "name": "Short",
        "assetType": "model", "description": "Short.", "tags": ["a", "b"]})
    print("FITS=%s" % details.description.fit_content)
    # Tags that aren't a list show none.
    details.show_asset({"id": "z", "assetBaseId": "third", "name": "No tags", "assetType": "model", "tags": null}, {})
    print("NO_TAGS=%s" % details.tags_row.visible)
    details.hide()
"""


def test_gallery_details_layout(godot_executable, tmp_path):
    """The details open at their final size and place, without a jump."""
    project = make_probe_project(tmp_path / "project", DETAILS_LAYOUT_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = [line for line in stdout.splitlines() if "=" in line]
    assert lines.count("STEADY=true") == 2, output
    assert "CAPPED=true" in lines, output
    assert "FITS=true" in lines, output
    assert "NO_TAGS=false" in lines, output
    assert "SCRIPT ERROR" not in stderr, output


def test_gallery_details_actions(godot_executable, tmp_path):
    """The action follows the account, the download and the editor import."""
    project = make_probe_project(
        tmp_path / "project",
        DETAILS_ACTIONS_PROBE,
        settings="[filesystem]\n\nimport/blender/enabled=false\n",
    )
    # Waits up to 20s for each of three imports, longer than the default
    # allows on a slow runner still importing the editor's own files.
    stdout, stderr = run_editor_probe(godot_executable, project, timeout=120)
    output = stdout + stderr
    lines = [line for line in stdout.splitlines() if "=" in line]
    assert (
        "ANONYMOUS=Get Full Plan…|false|"
        "Log in with Blendkit Full Plan to download any asset and support human artists ♥"
    ) in lines, output
    assert "BADGE=Full Plan|b35935" in lines, output
    assert "PLANS_BUTTON=b35935" in lines, output
    assert "LOGIN=true|Log In…" in lines, output
    assert "LOGIN_PENDING=true|Cancel Login" in lines, output
    assert (
        "FREE_PLAN=Get Full Plan…|false|"
        "Get Blendkit Full Plan to download any asset and support human artists ♥"
    ) in lines, output
    assert "LOGGED_IN=false" in lines, output
    assert "OTHER=Download|true|This asset can't be downloaded here." in lines, output
    assert "DOWNLOAD=Download|false|" in lines, output
    assert "DOWNLOAD_STYLED=false" in lines, output
    assert "POSTING=Downloading…|true|" in lines, output
    assert "PROGRESS=Cancel Download (23%)|false|" in lines, output
    assert "CANCEL_AT_ONCE=[]" in lines, output
    assert 'CANCEL_LATER=["t1"]' in lines, output
    assert "FRESH=Importing…" in lines, output
    assert "IMPORTED=true" in lines, output
    assert "BLEND=Show File" in lines, output
    assert "TEXTURE_IMPORTED=true" in lines, output
    assert "REIMPORTED=true" in lines, output
    assert "OLDER_BLEND=Download" in lines, output
    assert "NEWER_GLTF=Show File" in lines, output
    assert "SCRIPT ERROR" not in stderr, output


FILE_POINTER_PROBE = r"""
const FileReveal = preload("res://addons/blendkit/ui/file_reveal.gd")
const FilePointer = preload("res://addons/blendkit/ui/file_pointer.gd")

func pointer():
    for child in get_window().get_children():
        if child.get_script() == FilePointer:
            return child

## Where the pointer lands, once it found the file, and whether that is on
## [param widget].
func landing(widget: Control) -> String:
    for i in 6:
        await get_tree().process_frame
    var p = pointer()
    if p == null:
        return "none"
    return str(widget.get_global_rect().has_point(p.get_global_position() + p._target))

func check():
    # Indexed at startup, so reveal() doesn't fall back to the file manager.
    var path := "res://assets/pointer/model.tres"
    var dock := EditorInterface.get_file_system_dock()
    var tree: Tree = dock.find_children("*", "Tree", true, false)[0]
    var list: ItemList = dock.find_children("*", "ItemList", true, false)[0]
    FileReveal.reveal(path)
    await wait_until(func(): return pointer() != null, 10.0)
    print("TREE_LANDED=%s" % await landing(tree))
    print("TREE_FREED=%s" % await wait_until(func(): return pointer() == null, 5.0))
    # The split view selects the file in the file list.
    for button: Button in dock.find_children("*", "Button", true, false):
        if button.tooltip_text == "Change Split Mode":
            button.pressed.emit()
    FileReveal.reveal(path)
    print("LIST_LANDED=%s" % await landing(list))
    await wait_until(func(): return pointer() == null, 5.0)
    # A fresh file, indexed only once imported, well after the scan.
    var fresh := "res://assets/pointer/fresh.tres"
    FileAccess.open(fresh, FileAccess.WRITE).store_string('[gd_resource type="Resource" format=3]\n\n[resource]\n')
    EditorInterface.get_resource_filesystem().scan_sources()
    FileReveal.reveal(fresh)
    await wait_until(func(): return pointer() != null, 10.0)
    print("FRESH_LANDED=%s" % await landing(list))
    await wait_until(func(): return pointer() == null, 5.0)
    # A file the dock didn't select: no pointer, no errors.
    FilePointer.point_at("res://assets/pointer/missing.tres")
    print("MISSING=%s" % await landing(list))
"""


def test_file_pointer(godot_executable, tmp_path):
    """Show File points at the file in the FileSystem dock, in either layout."""
    project = make_probe_project(tmp_path / "project", FILE_POINTER_PROBE)
    (project / "assets" / "pointer").mkdir(parents=True)
    (project / "assets" / "pointer" / "model.tres").write_text(
        '[gd_resource type="Resource" format=3]\n\n[resource]\n'
    )
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = stdout.splitlines()
    assert "TREE_LANDED=true" in lines, output
    assert "TREE_FREED=true" in lines, output
    assert "LIST_LANDED=true" in lines, output
    assert "FRESH_LANDED=true" in lines, output
    assert "MISSING=none" in lines, output
    assert "SCRIPT ERROR" not in stderr, output


RACE_PROBE = r"""
func check():
    var gallery = find_gallery()
    var tasks = gallery.tasks
    show_gallery()
    gallery.project_toggle.button_pressed = true
    var reports := []
    var responses := []
    # A fast task is reported finished before the POST that started it returns.
    var post := func() -> Array:
        await get_tree().process_frame
        return ["race-1", ""]
    var run := func():
        responses.append(await tasks.start("race", post, func(task): reports.append(task.status)))
    run.call()
    print("POSTING=%s PENDING=%s" % [tasks.is_posting(), gallery.has_pending_work()])
    gallery.handle_task({"task_type": "asset_download", "task_id": "race-1", "status": "progress", "progress": 50})
    gallery.handle_task({"task_type": "asset_download", "task_id": "race-1", "status": "finished", "result": {}})
    # Send to Godot started meanwhile; it shows once the POST returns.
    gallery.handle_task({"task_type": "asset_download", "task_id": "web-3", "status": "created"})
    print("EARLY_REPORTS=%s WEB_EARLY=%d" % [reports, gallery.downloads.web_downloads.size()])
    while responses.is_empty():
        await get_tree().process_frame
    print("RESPONSE=%s" % [responses[0]])
    print("REPORTS=%s POSTING=%s RUNNING=%s" % [reports, tasks.is_posting(), tasks.has("race")])
    print("WEB=%s" % [gallery.downloads.web_downloads.keys()])
    await get_tree().process_frame
    print("TILES=%s" % [gallery.project_view.entries.map(func(e): return e.id)])

    # A newer request with the same key supersedes the running one.
    var superseded := []
    var slow := func() -> Array:
        await get_tree().process_frame
        return ["race-2", ""]
    var first := func():
        superseded.append(await tasks.start("race", slow, func(task): superseded.append(task.status)))
    first.call()
    var fast := func() -> Array:
        return ["race-3", ""]
    var second := func():
        responses.append(await tasks.start("race", fast, func(task): responses.append(task.status)))
    second.call()
    while superseded.is_empty():
        await get_tree().process_frame
    gallery.handle_task({"task_type": "search", "task_id": "race-2", "status": "finished"})
    gallery.handle_task({"task_type": "search", "task_id": "race-3", "status": "finished"})
    print("SUPERSEDED=%s SECOND=%s" % [superseded, responses.slice(1)])
    gallery.downloads.drop_vanished({})
    print("DROPPED=%d" % gallery.downloads.active_count())
"""


def test_gallery_early_task_race(godot_executable, tmp_path):
    """A task reported before its POST returns goes to the request, once."""
    project = make_probe_project(tmp_path / "project", RACE_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    assert "POSTING=true PENDING=true" in stdout, output
    assert "EARLY_REPORTS=[] WEB_EARLY=0" in stdout, output
    assert 'RESPONSE=["race-1", ""]' in stdout, output
    # only the latest early report is replayed
    assert 'REPORTS=["finished"] POSTING=false RUNNING=false' in stdout, output
    assert 'WEB=["web-3"]' in stdout, output
    assert 'TILES=["web-3"]' in stdout, output
    assert 'SUPERSEDED=[[]] SECOND=[["race-3", ""], "finished"]' in stdout, output
    assert "DROPPED=0" in stdout, output
    assert "SCRIPT ERROR" not in stderr, output


STALE_FILE_PROBE = r"""
const ID := "676596bd-d7fd-47db-a9b5-a4b0e35738e7"
const NOT_FOUND := 'server returned non-OK status (404): {"detail":"No AssetFile matches the given query.","statusCode":404}'

func asset(id: String, url: String) -> Dictionary:
    return {"id": id, "assetBaseId": "base", "name": "Tangerines", "assetType": "model", "canDownload": true,
        "files": [{"fileType": "gltf_godot", "downloadUrl": url}]}

func lookup(task_id: String, found: Dictionary) -> void:
    find_gallery().handle_task({"task_type": "search", "task_id": task_id, "status": "finished",
        "result": {"results": [found]}})

func fail(task_id: String) -> void:
    find_gallery().handle_task({"task_type": "asset_download", "task_id": task_id, "status": "error", "message": NOT_FOUND})

func state(gallery) -> String:
    var dl: Dictionary = gallery.downloads.get_download("base")
    return "%s|%s" % [dl.status, dl.message]

func check():
    var gallery = find_gallery()
    var downloads = gallery.downloads
    var posts := []
    downloads.post_download = func(a: Dictionary, file_type: String) -> Array:
        posts.append(["download", a.files[0].downloadUrl, file_type])
        return ["task-%d" % posts.size(), ""]
    downloads.post_lookup = func(a: Dictionary) -> Array:
        posts.append(["lookup", a.id])
        return ["task-%d" % posts.size(), ""]
    var stale := asset(ID, "old")
    gallery.search.results = [stale]
    gallery.details.show_asset(stale, {})
    await downloads.start(stale, "gltf_godot")
    print("STARTED=%s" % state(gallery))
    # The file is gone: look the asset up once and download its new file.
    fail("task-1")
    print("REFRESHING=%s ACTIVE=%d" % [state(gallery), downloads.active_count()])
    lookup("task-2", asset(ID, "new"))
    print("POSTS=%s" % [posts])
    print("RETRIED=%s" % state(gallery))
    print("RESULTS=%s" % gallery.search.results[0].files[0].downloadUrl)
    print("DETAILS=%s" % gallery.details.asset.files[0].downloadUrl)
    # Gone again, it gives up.
    fail("task-3")
    print("GAVE_UP=%s POSTS=%d" % [state(gallery), posts.size()])
    # A lookup that finds another asset doesn't retry.
    posts.clear()
    await downloads.start(stale, "gltf_godot")
    fail("task-1")
    lookup("task-2", asset("other", "new"))
    print("OTHER=%s POSTS=%s" % [state(gallery), posts])
    gallery.details.hide()
"""


def test_gallery_stale_file_retry(godot_executable, tmp_path):
    """A download whose file was regenerated on the server looks the asset
    up and retries once with its new files."""
    project = make_probe_project(tmp_path / "project", STALE_FILE_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = stdout.splitlines()
    stale = "The asset's files changed on Blendkit. Search again to download it."
    assert "STARTED=created|Starting download" in lines, output
    assert "REFRESHING=refreshing|Refreshing asset data ACTIVE=1" in lines, output
    assert (
        'POSTS=[["download", "old", "gltf_godot"], '
        '["lookup", "676596bd-d7fd-47db-a9b5-a4b0e35738e7"], '
        '["download", "new", "gltf_godot"]]'
    ) in lines, output
    assert "RETRIED=created|Starting download" in lines, output
    assert "RESULTS=new" in lines, output
    assert "DETAILS=new" in lines, output
    assert f"GAVE_UP=error|{stale} POSTS=3" in lines, output
    assert (
        f'OTHER=error|{stale} POSTS=[["download", "old", "gltf_godot"], '
        '["lookup", "676596bd-d7fd-47db-a9b5-a4b0e35738e7"]]'
    ) in lines, output
    # Logged once each time it gave up, not when the retry went on.
    assert output.count("Download failed:") == 2, output
    assert output.count(f"Download failed: {stale}") == 2, output
    assert "SCRIPT ERROR" not in stderr, output


LOOKUP_PROBE = r"""
const ID_A := "676596bd-d7fd-47db-a9b5-a4b0e35738e7"
const ID_B := "b9d80621-bb1f-4335-894a-18e41438be00"

func report(task_id: String, status: String, results: Array = []) -> void:
    find_gallery().handle_task({"task_type": "search", "task_id": task_id, "status": status,
        "result": {"results": results}})

func check():
    var gallery = find_gallery()
    var view = gallery.project_view
    var connection = gallery.plugin.connection
    var old_state = connection.state
    connection.state = connection.State.CONNECTED
    var posts := []
    var post_fails := [true]
    view.post_lookup = func(id: String, _asset_type: String) -> Array:
        posts.append(id)
        return ["", "unreachable"] if post_fails[0] else ["task-%d" % posts.size(), ""]
    # A failed POST waits for a reconnect or refresh, rather than looping.
    view._queue_lookup(ID_A, "model")
    view.next_lookup()
    print("POST_FAILED=%s RETRY=%s" % [posts, view._lookup_retry.keys()])
    post_fails[0] = false
    view.on_connected()
    # So does a task that ends in an error.
    report("task-2", "error")
    print("ERROR_RETRY=%s FAILED=%s" % [view._lookup_retry.keys(), view._lookup_failed.keys()])
    view.on_connected()
    # Not found, the asset isn't looked up again.
    report("task-3", "finished")
    print("NOT_FOUND=%s" % view._lookup_failed.has(ID_A))
    view._queue_lookup(ID_A, "model")
    view.on_connected()
    view.look_up_details(ID_A, "model")
    print("POSTS=%s" % [posts])
    # Another account may download the asset shown in the details.
    var asset := {"id": ID_B, "assetBaseId": "base", "name": "B", "assetType": "model",
        "canDownload": false, "files": [{"fileType": "gltf_godot"}]}
    gallery.details.show_asset(asset, {})
    gallery.plugin.auth.account_changed.emit()
    print("ACCOUNT_POSTS=%s" % [posts.slice(3)])
    var found := asset.duplicate()
    found.canDownload = true
    report("task-4", "finished", [found])
    # A search asset doesn't go into the project index.
    print("UPDATED=%s INDEXED=%s" % [gallery.details.asset.canDownload, view.project.has(ID_B)])
    gallery.details.hide()
    connection.state = old_state
"""


def test_gallery_lookup_retry(godot_executable, tmp_path):
    """Lookups that fail for other reasons than not finding the asset are
    tried again, and an account change looks up the asset in the details."""
    project = make_probe_project(tmp_path / "project", LOOKUP_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = stdout.splitlines()
    a = "676596bd-d7fd-47db-a9b5-a4b0e35738e7"
    b = "b9d80621-bb1f-4335-894a-18e41438be00"
    assert f'POST_FAILED=["{a}"] RETRY=["{a}"]' in lines, output
    assert f'ERROR_RETRY=["{a}"] FAILED=[]' in lines, output
    assert "NOT_FOUND=true" in lines, output
    assert f'POSTS=["{a}", "{a}", "{a}"]' in lines, output
    assert f'ACCOUNT_POSTS=["{b}"]' in lines, output
    assert "UPDATED=true INDEXED=false" in lines, output
    assert "SCRIPT ERROR" not in stderr, output


SCROLL_PROBE = r"""
func assets(from: int, to: int) -> Array:
    var result := []
    for i in range(from, to):
        result.append({"id": "id-%d" % i, "assetBaseId": "base-%d" % i, "name": "Asset %d" % i, "assetType": "model"})
    return result

func report(task_id: String, status: String, results: Array = [], next = null) -> void:
    find_gallery().handle_task({"task_type": "search", "task_id": task_id, "status": status,
        "message": "offline", "result": {"count": 1000, "results": results, "next": next}})

func frames(n: int) -> void:
    for i in n:
        await get_tree().process_frame

func near(search) -> String:
    var cards: Array = search.grid.get_children()
    return "%s %s" % [cards.front()._near_view, cards.back()._near_view]

func to_end(gallery) -> void:
    gallery.scroll.scroll_vertical = int(gallery.scroll.get_v_scroll_bar().max_value)
    await frames(3)

func check():
    var gallery = find_gallery()
    var search = gallery.search
    var connection = gallery.plugin.connection
    var old_state = connection.state
    connection.state = connection.State.CONNECTED
    var posts := []
    search.post_search = func(url: String, _asset_type: String) -> Array:
        posts.append(url)
        return ["task-%d" % posts.size(), ""]
    show_gallery()
    await frames(1)
    report("task-1", "finished", assets(0, 200), "https://x/page-2")
    await frames(3)
    # Far from the end, nothing loads, and the cards far below drop their
    # thumbnails.
    print("FIRST=%d POSTS=%d NEAR=%s" % [search.items.size(), posts.size(), near(search)])
    await to_end(gallery)
    print("MORE=%s LOADING=%s %s BUSY=%s NEAR=%s" % [posts.slice(1), search.more_box.visible,
        search.more_button.visible, gallery.spinner.visible, near(search)])
    # A failed page keeps the results, with Retry.
    report("task-2", "error")
    print("FAILED=%d %s %s" % [search.items.size(), search.more_button.visible, search.more_label.text])
    search.more_button.pressed.emit()
    # Repeats of shown assets are left out.
    report("task-3", "finished", assets(195, 210) + assets(205, 206))
    await to_end(gallery)
    print("RETRIED=%s ITEMS=%d RESULTS=%d MORE_SHOWN=%s END_POSTS=%d" % [posts.slice(2), search.items.size(),
        search.results.size(), search.more_box.visible, posts.size()])
    # A new search starts over, at the top, and loads the next page while its
    # results, shorter than the old ones, don't fill a tall view.
    gallery.scroll.custom_minimum_size.y = 1000
    await frames(3)
    search.request_search(true)
    report("task-4", "finished", assets(0, 3), "https://x/page-2")
    await frames(3)
    print("NEW=%s ITEMS=%d TOP=%s NEXT=%s" % [posts[3].contains("&page=1&"), search.items.size(),
        gallery.scroll.scroll_vertical == 0, posts.slice(4)])
    gallery.scroll.custom_minimum_size.y = 0
    connection.state = old_state
"""


def test_gallery_infinite_scroll(godot_executable, tmp_path):
    """Scrolled near the end, the search loads the next page and adds its new
    assets, with Retry when it fails; cards far from the view drop their
    thumbnails."""
    project = make_probe_project(tmp_path / "project", SCROLL_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = stdout.splitlines()
    assert "FIRST=200 POSTS=1 NEAR=true false" in lines, output
    assert 'MORE=["https://x/page-2"] LOADING=true false BUSY=false NEAR=false true' in lines, output
    assert "FAILED=200 true Loading more failed: offline" in lines, output
    assert (
        'RETRIED=["https://x/page-2"] ITEMS=210 RESULTS=210 MORE_SHOWN=false END_POSTS=3'
        in lines
    ), output
    assert 'NEW=true ITEMS=3 TOP=true NEXT=["https://x/page-2"]' in lines, output
    assert "SCRIPT ERROR" not in stderr, output


THUMBNAILS_PROBE = r"""
const ItemScene = preload("res://addons/blendkit/ui/gallery/gallery_item.tscn")
const ItemScript = preload("res://addons/blendkit/ui/gallery/gallery_item.gd")

func check():
    var view = find_gallery().project_view
    var png := OS.get_user_data_dir().path_join("bk_thumbnail_test.png")
    Image.create(4, 4, false, Image.FORMAT_RGB8).save_png(png)
    var box := Control.new()
    add_child(box)
    var items := []
    for i in 24:
        var item = ItemScene.instantiate()
        box.add_child(item)
        items.append(item)
        view._update_item(item, {"asset": {"name": "A%d" % i, "assetType": "model"}, "thumbnail": png}, {})
    var decoded := func() -> int:
        return items.filter(func(item): return item.thumb.texture != null).size()
    print("QUEUED=%d" % decoded.call())
    await get_tree().process_frame
    print("FIRST_FRAME=%d" % decoded.call())
    await wait_until(func(): return not ItemScript._decoding, 5)
    print("ALL=%d" % decoded.call())
    # A wide card shows the full thumbnail once it arrives, not the small.
    var full := OS.get_user_data_dir().path_join("bk_thumbnail_full.png")
    Image.create(8, 8, false, Image.FORMAT_RGB8).save_png(full)
    items[0].custom_minimum_size.x = ItemScript.SMALL_THUMB_SIZE * 2
    items[0].size.x = ItemScript.SMALL_THUMB_SIZE * 2
    items[0].set_thumbnail(full, "full")
    await wait_until(func(): return not ItemScript._decoding, 5)
    print("FULL=%d" % items[0].thumb.texture.get_width())
    # A thumbnail that can't be decoded falls back to the other one.
    items[1].size.x = ItemScript.SMALL_THUMB_SIZE * 2
    items[1].set_thumbnail(png + ".missing", "full")
    await wait_until(func(): return not ItemScript._decoding, 5)
    print("FALLBACK=%d" % items[1].thumb.texture.get_width())
    box.free()
"""


def test_project_thumbnails_per_frame(godot_executable, tmp_path):
    """Cards decode a few thumbnails per frame, only the one they show."""
    project = make_probe_project(tmp_path / "project", THUMBNAILS_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = stdout.splitlines()
    assert "QUEUED=0" in lines, output
    assert "FIRST_FRAME=8" in lines, output
    assert "ALL=24" in lines, output
    assert "FULL=8" in lines, output
    assert "FALLBACK=4" in lines, output
    assert "SCRIPT ERROR" not in stderr, output


POLYGONS_PROBE = r"""
const GalleryApi = preload("res://addons/blendkit/ui/gallery/gallery_api.gd")

func press(slider, x: float, pressed: bool) -> void:
    var event := InputEventMouseButton.new()
    event.button_index = MOUSE_BUTTON_LEFT
    event.pressed = pressed
    event.position = Vector2(x, 5)
    slider._gui_input(event)

func move(slider, x: float, pressed: bool = true) -> void:
    var event := InputEventMouseMotion.new()
    event.button_mask = MOUSE_BUTTON_MASK_LEFT if pressed else 0
    event.position = Vector2(x, 5)
    slider._gui_input(event)

func check():
    var gallery = find_gallery()
    var search = gallery.search
    var polygons = search.polygon_filter
    var row: Control = polygons.get_parent()
    print("LABEL=%s" % polygons.text)
    search.type_option.select(GalleryApi.ASSET_TYPES.find("printable"))
    search._on_type_selected(search.type_option.selected)
    print("PRINTABLE_SHOWN=%s" % row.visible)
    search.type_option.select(GalleryApi.ASSET_TYPES.find("scene"))
    search._on_type_selected(search.type_option.selected)
    print("SCENE_SHOWN=%s" % row.visible)
    search.type_option.select(GalleryApi.ASSET_TYPES.find("model"))
    search._on_type_selected(search.type_option.selected)
    print("MODEL_SHOWN=%s" % row.visible)
    var slider = polygons._slider
    slider.size = Vector2(400, 40)
    var changes := []
    polygons.range_changed.connect(func(): changes.append(polygons.text))
    # Drag the low grabber from 0 to the 10 stop; a click on the track moves
    # the nearest grabber there, then it drags to 10k.
    press(slider, slider._x(0), true)
    move(slider, slider._x(1))
    press(slider, slider._x(1), false)
    press(slider, slider._x(6), true)
    move(slider, slider._x(4))
    press(slider, slider._x(4), false)
    print("DRAGGED=%s" % [changes])
    print("SAVED=%s" % [search._get_meta("gallery_polygons", [])])
    # Dragged past the low grabber, the high one pushes it along.
    press(slider, slider._x(4), true)
    move(slider, slider._x(0))
    press(slider, slider._x(0), false)
    print("CLAMPED=%s %s" % [polygons.min_faces, polygons.max_faces])
    # Released outside the popup, the next motion without the button stops
    # the drag.
    press(slider, slider._x(1), true)
    move(slider, slider._x(5), false)
    move(slider, slider._x(5))
    print("RELEASED_OUTSIDE=%s %s" % [polygons.max_faces, slider._dragging])
    polygons._min_edit.text = "2.5k"
    polygons._max_edit.text = ""
    polygons._apply_edits()
    print("TYPED=%s" % polygons.text)
    polygons._min_edit.text = "lots"
    polygons._apply_edits()
    print("INVALID=%s %s" % [polygons.text, polygons._min_edit.text])
    var url := GalleryApi.build_search_url("", "", "model", "", "newest", false, false,
        polygons.min_faces, polygons.max_faces, 1, 30, "")
    print("URL_GTE=%s" % url.contains("faceCount_gte:2500+"))
    print("ANY_ENABLED=%s" % (not polygons._any_button.disabled))
    polygons._any_button.pressed.emit()
    print("CLEARED=%s %s" % [polygons.text, polygons._any_button.disabled])
"""


FLAGS_PROBE = r"""
const GalleryApi = preload("res://addons/blendkit/ui/gallery/gallery_api.gd")

func show_type(search, asset_type: String) -> void:
    search.type_option.select(GalleryApi.ASSET_TYPES.find(asset_type))
    search._on_type_selected(search.type_option.selected)
    print("%s=%s %s %s %s" % [asset_type.to_upper(), search.procedural_check.visible,
        search.procedural_check.button_pressed, search.animated_check.visible, search._flags()])

func check():
    var search = find_gallery().search
    show_type(search, "material")
    show_type(search, "model")
    show_type(search, "hdr")
    # Each type keeps its own Hide procedural.
    show_type(search, "model")
    search.procedural_check.button_pressed = true
    search.rigged_check.button_pressed = true
    show_type(search, "material")
    search.procedural_check.button_pressed = false
    show_type(search, "model")
    show_type(search, "material")
"""


def test_gallery_flags(godot_executable, tmp_path):
    """Hide procedural is on for materials and off for models by default and
    kept per type; Animated and Rigged show for models only."""
    project = make_probe_project(tmp_path / "project", FLAGS_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = stdout.splitlines()
    assert 'MATERIAL=true true false { "procedural": false }' in lines, output
    assert "MODEL=true false true {  }" in lines, output
    assert "HDR=false false false {  }" in lines, output
    assert 'MATERIAL=true true false { "procedural": false, "rig": true }' in lines, output
    assert 'MODEL=true true true { "procedural": false, "rig": true }' in lines, output
    assert 'MATERIAL=true false false { "rig": true }' in lines, output
    assert "SCRIPT ERROR" not in stderr, output


def test_gallery_polygons(godot_executable, tmp_path):
    """The Polygons filter shows for models and printables and edits a range."""
    project = make_probe_project(tmp_path / "project", POLYGONS_PROBE)
    stdout, stderr = run_editor_probe(godot_executable, project)
    output = stdout + stderr
    lines = stdout.splitlines()
    assert "LABEL=Any" in lines, output
    assert "PRINTABLE_SHOWN=true" in lines, output
    assert "SCENE_SHOWN=false" in lines, output
    assert "MODEL_SHOWN=true" in lines, output
    assert 'DRAGGED=["> 10", "10 - 1M", "10 - 10k"]' in lines, output
    assert "SAVED=[10, 10000]" in lines, output
    assert "CLAMPED=0 10" in lines, output
    assert "RELEASED_OUTSIDE=10 -1" in lines, output
    assert "TYPED=> 2.5k" in lines, output
    assert "INVALID=> 2.5k 2.5k" in lines, output
    assert "URL_GTE=true" in lines, output
    assert "ANY_ENABLED=true" in lines, output
    assert "CLEARED=Any true" in lines, output
    assert "SCRIPT ERROR" not in stderr, output

# ice-fire-data

Helper files for the personal **ICE & FIRE** Samsung TV app.

- `yt.html?v=VIDEO_ID` — trailer page using YouTube's official embedded player (Samsung TV apps can't embed YouTube directly: "Error 153", the player needs a web page origin).
- `data/*.json` — IMDb lists (genre top 1000s, lowest rated 100, top English-language movies) rebuilt daily by `.github/workflows/imdb-lists.yml` from the [IMDb non-commercial datasets](https://developer.imdb.com/non-commercial-datasets/), for personal non-commercial use.

Information courtesy of IMDb (https://www.imdb.com). Used with permission.

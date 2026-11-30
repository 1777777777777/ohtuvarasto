# ohtuvarasto

[![GHA_workflow_badge](https://github.com/1777777777777/ohtuvarasto/actions/workflows/main.yml/badge.svg)](https://github.com/1777777777777/ohtuvarasto/actions)

[![codecov](https://codecov.io/github/1777777777777/ohtuvarasto/graph/badge.svg?token=5FWQRHTNIQ)](https://codecov.io/github/1777777777777/ohtuvarasto)

## Run the web app

With [uv](https://docs.astral.sh/uv/) installed, run:

```sh
uv run flask --app src/web run
```

Open <http://127.0.0.1:5000>. Create a warehouse with a name and a capacity
in whole items. The page shows each warehouse's stock and free space. To
change stock, enter a quantity and choose **Add items** or **Remove items**.
Requests that exceed capacity or available stock leave the stock unchanged.
Deleting a warehouse also deletes its stock.

The app is intended for local use. Data is saved in
`src/instance/warehouses.sqlite3` and survives restarts.

## Tests

```sh
uv run pytest
```

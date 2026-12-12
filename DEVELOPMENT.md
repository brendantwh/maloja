# Development

Clone the repository and enter it.

```console
	git clone https://github.com/brendantwh/maloja
	cd maloja
```

## Environment

To avoid cluttering your system, consider using a [virtual environment](https://docs.python.org/3/tutorial/venv.html), or better yet run the included `docker-compose.yml` file.
Your IDE should let you run the file directly, otherwise you can execute `docker compose -f dev/docker-compose.yml -p maloja up --force-recreate --build`.


## Running the server

Use the environment variable `MALOJA_DATA_DIRECTORY` to force all user files into one central directory - this way, you can also quickly change between multiple configurations.


## Working on the web UI

Read [`DESIGN.md`](DESIGN.md) (the design language) and [`dev/ui/README.md`](dev/ui/README.md) (the decisions behind it, the rules for building something new, the wiring scripts rely on, and a seeded dev server) first. Coding agents start from [`AGENTS.md`](AGENTS.md).


## Further help

Feel free to ask on [the repository](https://github.com/brendantwh/maloja) if you need some help!

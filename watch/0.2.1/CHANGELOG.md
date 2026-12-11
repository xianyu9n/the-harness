# Changelog

## 0.2.1

- Watching Overleaf projects no longer opens a console window when git polls their commits in the background on Windows.

## 0.2.0

- New `watch` package: new commits on your Overleaf projects, your Hugging Face notifications and the runs of your Weights & Biases projects that end are channels of an agent identity, read with the logins git, `hf` and `wandb` already keep and without a model. Each has a `wake` policy (`all` or `off`; for W&B `failed` by default, `all` or `off`).

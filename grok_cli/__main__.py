"""CLI entry point for grok-cli."""

from __future__ import annotations

import sys

import click

from .config import Config, AVAILABLE_MODELS, CONFIG_DIR


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("-m", "--model", type=str, default=None, help=f"Model to use (default: grok-3)")
@click.option("-s", "--system", type=str, default=None, help="System prompt")
@click.option("-t", "--temperature", type=float, default=None, help="Temperature (0.0-2.0)")
@click.option("--max-tokens", type=int, default=None, help="Max response tokens")
@click.option("--search/--no-search", default=None, help="Enable/disable live web search")
@click.option("--stream/--no-stream", default=None, help="Enable/disable streaming")
@click.option("--tokens/--no-tokens", default=None, help="Show token usage after responses")
@click.option("--reasoning", type=click.Choice(["low", "medium", "high"]), default=None, help="Reasoning effort (mini models)")
@click.option("-p", "--prompt", type=str, default=None, help="One-shot prompt (non-interactive)")
@click.option("--api-key", type=str, default=None, envvar="XAI_API_KEY", help="xAI API key (or set XAI_API_KEY)")
@click.option("--init", is_flag=True, help="Initialize config file with API key")
@click.option("--models", is_flag=True, help="List available models and exit")
@click.argument("inline_prompt", nargs=-1, required=False)
def cli(
    model, system, temperature, max_tokens, search, stream, tokens,
    reasoning, prompt, api_key, init, models, inline_prompt,
):
    """grok — A terminal UI for xAI's Grok models.

    \b
    Interactive mode:  grok
    One-shot mode:     grok "what is the meaning of life?"
    One-shot (flag):   grok -p "explain quantum computing"
    With options:      grok -m grok-3-mini --search "latest AI news"
    """
    config = Config.load()

    # --init: interactive setup
    if init:
        _init_config(config)
        return

    # Apply CLI overrides
    if api_key:
        config.api_key = api_key
    if model:
        config.model = model
    if system:
        config.system_prompt = system
    if temperature is not None:
        config.temperature = temperature
    if max_tokens is not None:
        config.max_tokens = max_tokens
    if search is not None:
        config.live_search = search
    if stream is not None:
        config.stream = stream
    if tokens is not None:
        config.show_tokens = tokens
    if reasoning:
        config.reasoning_effort = reasoning

    # Validate API key
    if not config.api_key:
        click.echo("No API key found. Set XAI_API_KEY or run: grok --init", err=True)
        sys.exit(1)

    from .app import GrokApp
    app = GrokApp(config)

    # --models: list and exit
    if models:
        from .client import GrokClient
        client = GrokClient(config)
        for m in client.list_models():
            marker = " <-- current" if m == config.model else ""
            click.echo(f"  {m}{marker}")
        client.close()
        return

    # One-shot mode: inline args or -p flag
    one_shot_text = prompt or (" ".join(inline_prompt) if inline_prompt else None)

    # Check for piped stdin
    if not one_shot_text and not sys.stdin.isatty():
        one_shot_text = sys.stdin.read().strip()

    if one_shot_text:
        app.one_shot(one_shot_text)
    else:
        app.run()


def _init_config(config: Config) -> None:
    """Interactive first-time setup."""
    click.echo("\n  grok-cli setup\n")

    key = click.prompt("  xAI API key", default=config.api_key or "", show_default=False)
    if key:
        config.api_key = key

    click.echo(f"\n  Available models:")
    for i, m in enumerate(AVAILABLE_MODELS):
        marker = " (default)" if m == config.model else ""
        click.echo(f"    {i+1}. {m}{marker}")

    model_input = click.prompt(
        "\n  Model (name or number)",
        default=config.model,
        show_default=True,
    )
    if model_input.isdigit():
        idx = int(model_input) - 1
        if 0 <= idx < len(AVAILABLE_MODELS):
            config.model = AVAILABLE_MODELS[idx]
    else:
        config.model = model_input

    config.live_search = click.confirm("  Enable live web search by default?", default=config.live_search)

    config.save()
    click.echo(f"\n  Config saved to {CONFIG_DIR / 'config.json'}")
    click.echo("  Run 'grok' to start chatting!\n")


def main():
    cli()


if __name__ == "__main__":
    main()

"""Slash commands for grok-cli."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from .app import GrokApp


@dataclass
class SlashCommand:
    name: str
    aliases: list[str]
    description: str
    usage: str
    handler: Callable


def register_commands() -> dict[str, SlashCommand]:
    """Build the command registry. Handlers take (app, args_str)."""
    commands: dict[str, SlashCommand] = {}

    def _register(name: str, aliases: list[str], description: str, usage: str = ""):
        def decorator(fn: Callable):
            cmd = SlashCommand(name=name, aliases=aliases, description=description, usage=usage, handler=fn)
            commands[name] = cmd
            for alias in aliases:
                commands[alias] = cmd
            return fn
        return decorator

    # ── /help ──────────────────────────────────────────────────────────
    @_register("help", ["h", "?"], "Show available commands")
    def cmd_help(app: "GrokApp", args: str) -> str | None:
        lines = ["\n[bold cyan]Available Commands[/bold cyan]\n"]
        seen = set()
        for cmd in commands.values():
            if cmd.name in seen:
                continue
            seen.add(cmd.name)
            alias_str = f" ({', '.join('/' + a for a in cmd.aliases)})" if cmd.aliases else ""
            usage_str = f"  [dim]{cmd.usage}[/dim]" if cmd.usage else ""
            lines.append(f"  [green]/{cmd.name}[/green]{alias_str} — {cmd.description}{usage_str}")
        return "\n".join(lines) + "\n"

    # ── /clear ─────────────────────────────────────────────────────────
    @_register("clear", ["c"], "Clear conversation history")
    def cmd_clear(app: "GrokApp", args: str) -> str | None:
        app.messages.clear()
        app.messages.append({"role": "system", "content": app.config.system_prompt})
        return "[yellow]Conversation cleared.[/yellow]"

    # ── /model ─────────────────────────────────────────────────────────
    @_register("model", ["m"], "Switch model or list available models", "/model [name]")
    def cmd_model(app: "GrokApp", args: str) -> str | None:
        if not args.strip():
            models = app.client.list_models()
            lines = ["[bold cyan]Available Models[/bold cyan]\n"]
            for m in models:
                marker = " [green]<-- current[/green]" if m == app.config.model else ""
                lines.append(f"  {m}{marker}")
            return "\n".join(lines) + "\n"

        new_model = args.strip()
        app.config.model = new_model
        return f"[green]Switched to model:[/green] {new_model}"

    # ── /system ────────────────────────────────────────────────────────
    @_register("system", ["sys"], "Set or show system prompt", "/system [prompt]")
    def cmd_system(app: "GrokApp", args: str) -> str | None:
        if not args.strip():
            return f"[cyan]Current system prompt:[/cyan]\n{app.config.system_prompt}"
        app.config.system_prompt = args.strip()
        # Update the system message in conversation
        if app.messages and app.messages[0]["role"] == "system":
            app.messages[0]["content"] = args.strip()
        else:
            app.messages.insert(0, {"role": "system", "content": args.strip()})
        return f"[green]System prompt updated.[/green]"

    # ── /temperature ───────────────────────────────────────────────────
    @_register("temperature", ["temp", "t"], "Set temperature (0.0-2.0)", "/temperature 0.7")
    def cmd_temperature(app: "GrokApp", args: str) -> str | None:
        if not args.strip():
            return f"[cyan]Current temperature:[/cyan] {app.config.temperature}"
        try:
            val = float(args.strip())
            if not 0.0 <= val <= 2.0:
                return "[red]Temperature must be between 0.0 and 2.0[/red]"
            app.config.temperature = val
            return f"[green]Temperature set to:[/green] {val}"
        except ValueError:
            return "[red]Invalid number. Usage: /temperature 0.7[/red]"

    # ── /tokens ────────────────────────────────────────────────────────
    @_register("tokens", ["usage"], "Toggle token usage display")
    def cmd_tokens(app: "GrokApp", args: str) -> str | None:
        app.config.show_tokens = not app.config.show_tokens
        state = "on" if app.config.show_tokens else "off"
        return f"[green]Token usage display:[/green] {state}"

    # ── /search ────────────────────────────────────────────────────────
    @_register("search", ["live"], "Toggle xAI live search (real-time web data)")
    def cmd_search(app: "GrokApp", args: str) -> str | None:
        app.config.live_search = not app.config.live_search
        state = "on" if app.config.live_search else "off"
        emoji = "enabled — Grok will search the web" if app.config.live_search else "disabled"
        return f"[green]Live search:[/green] {state} ({emoji})"

    # ── /reasoning ─────────────────────────────────────────────────────
    @_register("reasoning", ["reason", "think"], "Set reasoning effort for mini models", "/reasoning [low|medium|high|off]")
    def cmd_reasoning(app: "GrokApp", args: str) -> str | None:
        if not args.strip():
            current = app.config.reasoning_effort or "off"
            return f"[cyan]Reasoning effort:[/cyan] {current}"
        val = args.strip().lower()
        if val == "off":
            app.config.reasoning_effort = ""
            return "[green]Reasoning effort:[/green] off"
        if val not in ("low", "medium", "high"):
            return "[red]Valid options: low, medium, high, off[/red]"
        app.config.reasoning_effort = val
        return f"[green]Reasoning effort set to:[/green] {val}"

    # ── /stream ────────────────────────────────────────────────────────
    @_register("stream", [], "Toggle streaming mode")
    def cmd_stream(app: "GrokApp", args: str) -> str | None:
        app.config.stream = not app.config.stream
        state = "on" if app.config.stream else "off"
        return f"[green]Streaming:[/green] {state}"

    # ── /history ───────────────────────────────────────────────────────
    @_register("history", ["hist"], "Show conversation message count and roles")
    def cmd_history(app: "GrokApp", args: str) -> str | None:
        if len(app.messages) <= 1:
            return "[dim]No conversation history (system prompt only).[/dim]"
        lines = [f"[cyan]Conversation: {len(app.messages)} messages[/cyan]\n"]
        for i, msg in enumerate(app.messages):
            role = msg["role"]
            preview = msg["content"][:80].replace("\n", " ")
            if len(msg["content"]) > 80:
                preview += "..."
            color = {"system": "yellow", "user": "green", "assistant": "blue"}.get(role, "white")
            lines.append(f"  [{color}]{i}. {role}[/{color}]: {preview}")
        return "\n".join(lines) + "\n"

    # ── /export ────────────────────────────────────────────────────────
    @_register("export", ["save"], "Export conversation to JSON file", "/export [filename]")
    def cmd_export(app: "GrokApp", args: str) -> str | None:
        filename = args.strip() or "grok-conversation.json"
        if not filename.endswith(".json"):
            filename += ".json"
        try:
            with open(filename, "w") as f:
                json.dump({
                    "model": app.config.model,
                    "messages": app.messages,
                }, f, indent=2)
            return f"[green]Conversation exported to:[/green] {filename}"
        except OSError as e:
            return f"[red]Export failed: {e}[/red]"

    # ── /compact ───────────────────────────────────────────────────────
    @_register("compact", [], "Summarize conversation to reduce context size")
    def cmd_compact(app: "GrokApp", args: str) -> str | None:
        if len(app.messages) <= 3:
            return "[dim]Conversation too short to compact.[/dim]"
        # Ask Grok to summarize the conversation so far
        summary_messages = [
            {"role": "system", "content": "Summarize the following conversation in a concise paragraph, preserving key decisions, facts, and context."},
            {"role": "user", "content": json.dumps(app.messages[1:], indent=2)},  # skip system
        ]
        try:
            summary, _ = app.client.complete(summary_messages, override_model="grok-3-mini-fast")
            sys_prompt = app.messages[0] if app.messages[0]["role"] == "system" else {"role": "system", "content": app.config.system_prompt}
            old_count = len(app.messages)
            app.messages = [
                sys_prompt,
                {"role": "assistant", "content": f"[Conversation summary]: {summary}"},
            ]
            return f"[green]Compacted {old_count} messages down to 2.[/green]\n[dim]Summary:[/dim] {summary[:200]}..."
        except Exception as e:
            return f"[red]Compact failed: {e}[/red]"

    # ── /maxtokens ─────────────────────────────────────────────────────
    @_register("maxtokens", ["max"], "Set max response tokens", "/maxtokens 4096")
    def cmd_maxtokens(app: "GrokApp", args: str) -> str | None:
        if not args.strip():
            return f"[cyan]Max tokens:[/cyan] {app.config.max_tokens}"
        try:
            val = int(args.strip())
            if val < 1:
                return "[red]Must be a positive integer.[/red]"
            app.config.max_tokens = val
            return f"[green]Max tokens set to:[/green] {val}"
        except ValueError:
            return "[red]Invalid number. Usage: /maxtokens 4096[/red]"

    # ── /config ────────────────────────────────────────────────────────
    @_register("config", ["settings"], "Show current configuration")
    def cmd_config(app: "GrokApp", args: str) -> str | None:
        lines = ["[bold cyan]Current Configuration[/bold cyan]\n"]
        lines.append(f"  [green]Model:[/green]        {app.config.model}")
        lines.append(f"  [green]Temperature:[/green]  {app.config.temperature}")
        lines.append(f"  [green]Max Tokens:[/green]   {app.config.max_tokens}")
        lines.append(f"  [green]Streaming:[/green]    {'on' if app.config.stream else 'off'}")
        lines.append(f"  [green]Live Search:[/green]  {'on' if app.config.live_search else 'off'}")
        lines.append(f"  [green]Show Tokens:[/green]  {'on' if app.config.show_tokens else 'off'}")
        lines.append(f"  [green]Reasoning:[/green]    {app.config.reasoning_effort or 'off'}")
        lines.append(f"  [green]System:[/green]       {app.config.system_prompt[:60]}...")
        return "\n".join(lines) + "\n"

    # ── /save-config ───────────────────────────────────────────────────
    @_register("save-config", ["sc"], "Save current settings to ~/.grok-cli/config.json")
    def cmd_save_config(app: "GrokApp", args: str) -> str | None:
        app.config.save()
        return "[green]Config saved to ~/.grok-cli/config.json[/green]"

    # ── /exit ──────────────────────────────────────────────────────────
    @_register("exit", ["quit", "q"], "Exit grok-cli")
    def cmd_exit(app: "GrokApp", args: str) -> str | None:
        raise SystemExit(0)

    return commands


def parse_command(text: str) -> tuple[str, str] | None:
    """Parse a slash command. Returns (command_name, args) or None."""
    text = text.strip()
    if not text.startswith("/"):
        return None
    parts = text[1:].split(None, 1)
    if not parts:
        return None
    return parts[0].lower(), parts[1] if len(parts) > 1 else ""

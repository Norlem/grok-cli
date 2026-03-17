"""Main application loop for grok-cli."""

from __future__ import annotations

import sys

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.styles import Style as PTStyle

from .client import GrokClient
from .commands import parse_command, register_commands
from .config import Config, PROMPT_HISTORY_FILE, CONFIG_DIR
from .renderer import (
    console,
    print_command_result,
    print_error,
    print_info,
    print_welcome,
    render_static,
    render_streaming,
)


class GrokApp:
    """Interactive TUI application."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.client = GrokClient(config)
        self.messages: list[dict] = [
            {"role": "system", "content": config.system_prompt}
        ]
        self.commands = register_commands()
        self._multiline = False

    def _build_completer(self) -> WordCompleter:
        cmd_names = sorted(set("/" + c.name for c in self.commands.values()))
        return WordCompleter(cmd_names, sentence=True)

    def _build_prompt_session(self) -> PromptSession:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        style = PTStyle.from_dict({
            "prompt": "#00cc00 bold",
        })

        bindings = KeyBindings()

        @bindings.add("c-t")
        def _toggle_multiline(event):
            self._multiline = not self._multiline
            # Can't dynamically switch, but we signal it

        return PromptSession(
            history=FileHistory(str(PROMPT_HISTORY_FILE)),
            completer=self._build_completer(),
            style=style,
            multiline=False,
            enable_history_search=True,
            complete_while_typing=False,
        )

    def _get_prompt_text(self) -> str:
        model_short = self.config.model.replace("grok-", "g")
        search_flag = " S" if self.config.live_search else ""
        return f"[{model_short}{search_flag}] > "

    def _handle_command(self, text: str) -> bool:
        """Handle a slash command. Returns True if it was a command."""
        parsed = parse_command(text)
        if parsed is None:
            return False

        cmd_name, args = parsed
        if cmd_name not in self.commands:
            print_error(f"Unknown command: /{cmd_name}. Type /help for available commands.")
            return True

        result = self.commands[cmd_name].handler(self, args)
        if result:
            print_command_result(result)
        return True

    def _send_message(self, user_input: str) -> None:
        """Send a message to Grok and display the response."""
        self.messages.append({"role": "user", "content": user_input})

        # Trim history if too long
        max_msgs = self.config.max_history_messages
        if len(self.messages) > max_msgs:
            system = self.messages[0]
            self.messages = [system] + self.messages[-(max_msgs - 1):]

        try:
            if self.config.stream:
                content, usage = render_streaming(
                    self.client.stream(self.messages),
                    show_tokens=self.config.show_tokens,
                )
            else:
                content, usage = self.client.complete(self.messages)
                render_static(
                    content,
                    show_tokens=self.config.show_tokens,
                    usage=usage,
                )

            if content:
                self.messages.append({"role": "assistant", "content": content})

        except KeyboardInterrupt:
            console.print("\n[dim]Response interrupted.[/dim]\n")
        except Exception as e:
            error_msg = str(e)
            if "401" in error_msg:
                print_error("Authentication failed. Check your XAI_API_KEY or run /config.")
            elif "429" in error_msg:
                print_error("Rate limited. Wait a moment and try again.")
            elif "model" in error_msg.lower():
                print_error(f"Model error: {error_msg}\nTry /model to switch models.")
            else:
                print_error(f"API error: {error_msg}")
            # Remove the failed user message
            if self.messages and self.messages[-1]["role"] == "user":
                self.messages.pop()

    def run(self) -> None:
        """Main interactive loop."""
        print_welcome(self.config.model, self.config.live_search)
        session = self._build_prompt_session()

        while True:
            try:
                prompt_text = self._get_prompt_text()
                user_input = session.prompt(
                    prompt_text,
                    multiline=self._multiline,
                )

                if not user_input.strip():
                    continue

                # Check for slash commands
                if self._handle_command(user_input):
                    continue

                # Regular message
                self._send_message(user_input)

            except KeyboardInterrupt:
                console.print("\n[dim]Use /exit or Ctrl-D to quit.[/dim]")
                continue
            except EOFError:
                console.print("\n[dim]Goodbye.[/dim]")
                break

        self.client.close()

    def one_shot(self, prompt: str) -> None:
        """Single prompt, print response, exit."""
        self.messages.append({"role": "user", "content": prompt})
        try:
            if self.config.stream:
                content, _ = render_streaming(
                    self.client.stream(self.messages),
                    show_tokens=self.config.show_tokens,
                )
            else:
                content, usage = self.client.complete(self.messages)
                render_static(content, show_tokens=self.config.show_tokens, usage=usage)
        except Exception as e:
            print_error(str(e))
            sys.exit(1)
        finally:
            self.client.close()

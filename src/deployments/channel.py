"""Channel deployment for Auto Agent - IM platform integration."""

import os
import asyncio
from typing import Any, Optional, TYPE_CHECKING, Callable
from abc import ABC, abstractmethod

if TYPE_CHECKING:
    try:
        from slack_bolt import App
        from slack_bolt.adapter.socket_mode import SocketModeHandler
    except ImportError:
        pass
    try:
        import discord
        from discord.ext import commands
    except ImportError:
        pass

from agents.coder import CoderAgent
from agents.automation import AutomationAgent


class ChannelHandler(ABC):
    """Base class for channel handlers."""

    @abstractmethod
    async def send_message(self, channel: str, message: str) -> None:
        """Send a message to a channel."""
        pass

    @abstractmethod
    async def start_listening(self) -> None:
        """Start listening for messages."""
        pass


class SlackHandler(ChannelHandler):
    """
    Slack bot handler.

    Requires SLACK_BOT_TOKEN and SLACK_APP_TOKEN environment variables.
    """

    def __init__(self) -> None:
        self.bot_token = os.environ.get("SLACK_BOT_TOKEN")
        self.app_token = os.environ.get("SLACK_APP_TOKEN")
        self._agents: dict[str, Any] = {
            "coder": CoderAgent(),
            "automation": AutomationAgent(),
        }
        self._app: Any = None

    async def _get_agent(self, channel: str) -> Any:
        """Get agent for a channel (could be extended for channel-specific agents)."""
        return self._agents["coder"]

    async def send_message(self, channel: str, message: str) -> None:
        """Send a message to a Slack channel."""
        if self._app is None:
            raise RuntimeError("Slack app not initialized")

        self._app.client.chat_postMessage(channel=channel, text=message)

    async def start_listening(self) -> None:
        """Start the Slack bot."""
        try:
            from slack_bolt import App
            from slack_bolt.adapter.socket_mode import SocketModeHandler

            self._app = App(token=self.bot_token)

            @self._app.event("message")
            async def handle_message(event: dict[str, Any], say: Any) -> None:
                # Skip bot messages and messages without text
                if "subtype" in event or "text" not in event:
                    return

                channel = event["channel"]
                user_input = event["text"]

                # Check if message mentions the bot
                bot_id = self._app.client.auth_test()["user_id"]
                if f"<@{bot_id}>" not in user_input:
                    return

                # Remove bot mention from input
                user_input = user_input.replace(f"<@{bot_id}>", "").strip()

                # Get agent and process
                agent = await self._get_agent(channel)
                result = await agent.run(user_input)

                # Send response
                await self.send_message(channel, str(result.data))

            handler = SocketModeHandler(self._app, self.app_token)
            handler.start()

        except ImportError:
            raise RuntimeError(
                "Slack dependencies not installed. "
                "Install with: pip install auto-agent[channel]"
            )
        except Exception as e:
            raise RuntimeError(f"Failed to start Slack bot: {e}")


class DiscordHandler(ChannelHandler):
    """
    Discord bot handler.

    Requires DISCORD_BOT_TOKEN environment variable.
    """

    def __init__(self) -> None:
        self.bot_token = os.environ.get("DISCORD_BOT_TOKEN")
        self._agents: dict[str, Any] = {
            "coder": CoderAgent(),
            "automation": AutomationAgent(),
        }
        self._client: Any = None

    async def _get_agent(self, channel_id: str) -> Any:
        """Get agent for a channel."""
        return self._agents["coder"]

    async def send_message(self, channel: str, message: str) -> None:
        """Send a message to a Discord channel."""
        if self._client is None:
            raise RuntimeError("Discord client not initialized")

        # Find the channel
        discord_channel = self._client.get_channel(int(channel))
        if discord_channel:
            await discord_channel.send(message)

    async def start_listening(self) -> None:
        """Start the Discord bot."""
        try:
            import discord
            from discord.ext import commands

            intents = discord.Intents.default()
            intents.message_content = True
            self._client = commands.Bot(command_prefix="!", intents=intents)

            @self._client.event
            async def on_ready() -> None:
                print(f"Discord bot logged in as {self._client.user}")

            @self._client.event
            async def on_message(message: Any) -> None:
                # Ignore bot messages
                if message.author.bot:
                    return

                # Check if message mentions the bot
                if self._client.user in message.mentions:
                    # Get user input (remove bot mention)
                    user_input = message.content.replace(
                        f"<@{self._client.user.id}>", ""
                    ).strip()

                    # Get agent and process
                    agent = await self._get_agent(str(message.channel.id))
                    result = await agent.run(user_input)

                    # Send response
                    await message.channel.send(str(result.data))

                # Process commands
                await self._client.process_commands(message)

            await self._client.start(self.bot_token)

        except ImportError:
            raise RuntimeError(
                "Discord dependencies not installed. "
                "Install with: pip install auto-agent[channel]"
            )
        except Exception as e:
            raise RuntimeError(f"Failed to start Discord bot: {e}")


class ChannelManager:
    """
    Manages multiple channel handlers.

    Usage:
        manager = ChannelManager()
        manager.add_handler("slack", SlackHandler())
        await manager.start()
    """

    def __init__(self) -> None:
        self._handlers: dict[str, ChannelHandler] = {}

    def add_handler(self, name: str, handler: ChannelHandler) -> None:
        """Add a channel handler."""
        self._handlers[name] = handler

    def remove_handler(self, name: str) -> None:
        """Remove a channel handler."""
        self._handlers.pop(name, None)

    async def start(self, names: list[str] | None = None) -> None:
        """Start all or specified channel handlers."""
        handlers_to_start = names or list(self._handlers.keys())

        tasks = []
        for name in handlers_to_start:
            if name in self._handlers:
                tasks.append(self._handlers[name].start_listening())

        await asyncio.gather(*tasks, return_exceptions=True)

    async def broadcast(self, message: str, channels: list[str] | None = None) -> None:
        """Broadcast a message to all or specified channels."""
        channel_names = channels or list(self._handlers.keys())

        for name in channel_names:
            if name in self._handlers:
                # This would need channel-specific implementation
                pass


def create_slack_bot() -> SlackHandler:
    """Create a Slack bot handler."""
    return SlackHandler()


def create_discord_bot() -> DiscordHandler:
    """Create a Discord bot handler."""
    return DiscordHandler()


# Convenience function for running a channel bot
async def run_channel_bot(platform: str) -> None:
    """
    Run a bot on the specified platform.

    Args:
        platform: Platform name ("slack" or "discord")

    Environment variables required:
        - Slack: SLACK_BOT_TOKEN, SLACK_APP_TOKEN
        - Discord: DISCORD_BOT_TOKEN
    """
    handler: ChannelHandler
    if platform == "slack":
        handler = create_slack_bot()
    elif platform == "discord":
        handler = create_discord_bot()
    else:
        raise ValueError(f"Unsupported platform: {platform}")

    await handler.start_listening()

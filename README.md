# WiZ Light for Claude Code

Turn your [WiZ smart bulb](https://www.wizconnected.com/) into a real-time activity indicator for [Claude Code](https://code.claude.com/docs/en/overview).

The bulb lights up when Claude is working, turns off when it's done, stays blue while Claude is waiting for you, and flashes green when tasks complete.

## How It Works

Uses [Claude Code hooks](https://code.claude.com/docs/en/hooks) to run small bash scripts that send UDP commands directly to your WiZ bulb on the local network. The scripts don't wait for the bulb, so they don't slow Claude down.

| Claude Code Event | Bulb Behavior |
|---|---|
| You send a prompt | Warm white ON (2700K, 80%) |
| Claude finishes, you interrupt it, or the API fails | OFF |
| Session ends | OFF |
| Claude needs permission or input | Blue until you answer |
| Task completed | Green flash, then back to how it was |

After you approve a command, the light turns white again when that command finishes, because Claude Code has no event for the approval itself.

If you run several sessions at once, the bulb shows whichever event came last.

## Requirements

- A [WiZ](https://www.wizconnected.com/) smart bulb on the same WiFi network
- [Claude Code](https://code.claude.com/docs/en/overview) CLI, ideally 2.1.335 or later (on older versions, the bulb stays on when you interrupt Claude or the API fails, and stays blue after you answer)
- macOS or Linux, with `python3` (used by the installer, and for signing on newer bulbs)

## Install

```bash
git clone https://github.com/serafinsanchez/claude-code-wiz-light.git
cd claude-code-wiz-light
./install.sh
```

The installer will:
1. Ask for your bulb's IP address (find it in the WiZ app under Device Info)
2. Test the bulb, and ask for a signing key if its firmware needs one
3. Copy scripts to `~/.claude/hooks/wiz/`
4. Add hooks to your Claude Code settings
5. Run a quick light test

To update, `git pull` and run `./install.sh` again. It keeps your bulb's IP address, and saves any scripts you customized with a `.bak` extension before replacing them.

## Uninstall

```bash
./uninstall.sh
```

Removes the scripts and hook configuration. Your other Claude Code hooks are preserved.

## Finding Your Bulb's IP Address

Open the **WiZ app** > tap your bulb > **Settings** (gear icon) > **Device info** > look for **IP address**.

## Customization

Edit the installed scripts in `~/.claude/hooks/wiz/` to change behavior:

### Change the working light color/brightness

Edit `~/.claude/hooks/wiz/wiz-on.sh`:

```bash
# Warm white at 80%
'{"id":1,"method":"setPilot","params":{"state":true,"temp":2700,"dimming":80}}'

# Cool daylight at full brightness
'{"id":1,"method":"setPilot","params":{"state":true,"temp":6200,"dimming":100}}'

# Custom RGB color (purple)
'{"id":1,"method":"setPilot","params":{"state":true,"r":128,"g":0,"b":255,"dimming":100}}'
```

### Change notification/completion colors

Edit `wiz-notify.sh` or `wiz-complete.sh` and modify the RGB values in the `setPilot` call.

### Change the bulb IP

Edit `~/.claude/hooks/wiz/wiz.conf`, or set the `WIZ_BULB_IP` environment variable, which takes precedence:

```bash
export WIZ_BULB_IP=192.168.1.100
```

### Available parameters

| Parameter | Range | Description |
|---|---|---|
| `state` | `true`/`false` | Power on/off |
| `temp` | 2200-6500 | Color temperature in Kelvin |
| `dimming` | 10-100 | Brightness percentage |
| `r`, `g`, `b` | 0-255 | RGB color values |
| `sceneId` | 1-36, 40, 1000 | Built-in light scenes |
| `speed` | 10-200 | Dynamic scene speed |

## How It Works (Technical)

WiZ bulbs run a local UDP server on port 38899 that accepts JSON commands, with no cloud involved. The scripts send packets with bash's built-in `/dev/udp`:

```bash
echo -n '{"id":1,"method":"setPilot","params":{"state":true}}' > /dev/udp/192.168.1.100/38899
```

The hooks are configured in `~/.claude/settings.json`.

### Signed commands

Some newer WiZ firmware still answers status requests but rejects commands that aren't signed. If the installer finds that your bulb is one of these, it asks for a key. In the WiZ app, export your home for local integration and copy `udp_signing_key` from the exported JSON file. The key is stored in `~/.claude/hooks/wiz/wiz.conf`, readable only by you.

## Troubleshooting

**Bulb doesn't respond:**
- Verify the IP: open the WiZ app > Device Info
- Check you're on the same WiFi network
- Make sure "Allow Local Communication" is enabled in the WiZ app
- Run `./install.sh` again. It tests the bulb and tells you what's wrong, including when a firmware update has started requiring signed commands

**Bulb IP changed:**
- WiZ bulbs get IPs via DHCP, so the IP may change. Set a static IP/DHCP reservation in your router, or update `~/.claude/hooks/wiz/wiz.conf`.

**Scripts work manually but not via hooks:**
- Run `claude --debug` to see hook execution logs
- Check `~/.claude/settings.json` is valid JSON

**The bulb overrides colors you set another way:**
- The hooks set the light on every prompt and turn it off after every response. If you also control lights from Claude with [wiz-light-mcp](https://github.com/serafinsanchez/wiz-light-mcp), use a different bulb for that.

## Development

```bash
python3 -m unittest discover tests
```

The tests install into a temporary home folder and use a simulated bulb, so no hardware is needed.

## License

MIT

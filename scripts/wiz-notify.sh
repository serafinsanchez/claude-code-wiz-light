#!/bin/bash
"$(dirname "$0")/wiz-send.sh" '{"id":1,"method":"setPilot","params":{"state":true,"r":0,"g":100,"b":255,"dimming":100}}' notify

#!/bin/bash
# Granite - Add a new team member
set -uo pipefail
cd "$(dirname "$0")"
BACKEND="$(pwd)/backend"

if [ ! -x "$BACKEND/.venv/bin/granite" ]; then
    echo "Granite environment not found. Please run start.command first to set up the system."
    exit 1
fi

echo ""
echo "===================================================================="
echo "  Granite Buyer Intelligence - Add Team Member"
echo "===================================================================="
read -p "Enter new user's email: " USER_EMAIL
if [ -z "$USER_EMAIL" ]; then
    echo "Email cannot be empty."
    exit 1
fi

read -p "Enter role (admin / analyst / sales / viewer) [analyst]: " USER_ROLE
USER_ROLE=${USER_ROLE:-analyst}

"$BACKEND/.venv/bin/granite" create-user --email "$USER_EMAIL" --role "$USER_ROLE"
echo ""

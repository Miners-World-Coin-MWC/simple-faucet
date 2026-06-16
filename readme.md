# MinersWorldCoin Faucet

A Flask based MWC faucet with:

- Proof of Work anti-bot protection
- Address cooldowns
- IP cooldowns
- Discord webhook alerts
- Automatic transaction creation/signing
- Faucet statistics API

## Install

Clone:

git clone <repo>

Enter folder:

cd faucet

Install dependencies:

pip install -r requirements.txt

## Setup

Create .env

FAUCET_PRIVKEY=
FAUCET_ADDRESS=
DISCORD_WEBHOOK=

## Run

python faucet.py

Faucet runs on:

http://127.0.0.1:5000
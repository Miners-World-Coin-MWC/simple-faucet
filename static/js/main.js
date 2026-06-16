const claimBtn = document.getElementById('claimBtn');
const addressInput = document.getElementById('address');

const statusCard = document.getElementById('statusCard');
const statusBox = document.getElementById('status');

const API_URL = '/claim';
const STATS_URL = '/stats';

const CLAIM_STORAGE_KEY = 'mwc_last_claim';

async function sha256(text) {

    const buffer =
        await crypto.subtle.digest(
            'SHA-256',
            new TextEncoder().encode(text)
        );

    return Array.from(
        new Uint8Array(buffer)
    )
    .map(
        b => b.toString(16)
        .padStart(2, '0')
    )
    .join('');
}

async function mineChallenge(
    challenge,
    difficulty
) {

    let nonce = 0;

    const target =
        '0'.repeat(difficulty);

    while (true) {

        const hash =
            await sha256(
                challenge + nonce
            );

        if (
            hash.startsWith(target)
        ) {

            return {
                nonce,
                hash
            };
        }

        nonce++;

        if (
            nonce % 1000 === 0
        ) {

            claimBtn.innerText =
                `⛏ Mining Proof... ${nonce.toLocaleString()}`;

            await new Promise(
                resolve =>
                    setTimeout(
                        resolve,
                        0
                    )
            );
        }
    }
}

function showStatus(message, type) {

    statusCard.classList.remove('hidden');

    statusBox.style.display = 'block';

    statusBox.className = `status ${type}`;

    statusBox.innerHTML = message;
}

function hideStatus() {

    statusCard.classList.add('hidden');

    statusBox.style.display = 'none';
}

function saveClaimStatus(html, type) {

    localStorage.setItem(
        CLAIM_STORAGE_KEY,
        JSON.stringify({
            html,
            type,
            timestamp: Date.now()
        })
    );
}

function loadSavedClaimStatus() {

    const raw = localStorage.getItem(CLAIM_STORAGE_KEY);

    if (!raw) {
        hideStatus();
        return;
    }

    try {

        const data = JSON.parse(raw);

        const age = Date.now() - data.timestamp;

        if (age > 3600000) {

            localStorage.removeItem(
                CLAIM_STORAGE_KEY
            );

            hideStatus();

            return;
        }

        showStatus(
            data.html,
            data.type
        );

        startCooldownTimer();

    } catch (err) {

        console.error(err);

        hideStatus();
    }
}

function isValidMWCAddress(address) {

    if (!address) return false;

    return (
        address.startsWith('mwc1') ||
        /^[1-9A-HJ-NP-Za-km-z]{26,60}$/.test(address)
    );
}

function formatUptime(seconds) {

    const days =
        Math.floor(seconds / 86400);

    const hours =
        Math.floor(
            (seconds % 86400) / 3600
        );

    const minutes =
        Math.floor(
            (seconds % 3600) / 60
        );

    return `${days}d ${hours}h ${minutes}m`;
}

function formatCountdown(seconds) {

    const hours =
        Math.floor(seconds / 3600);

    const minutes =
        Math.floor(
            (seconds % 3600) / 60
        );

    const secs =
        seconds % 60;

    if (hours > 0) {
        return `${hours}h ${minutes}m ${secs}s`;
    }

    return `${minutes}m ${secs}s`;
}

function startCooldownTimer() {

    const timer =
        document.getElementById(
            'cooldownTimer'
        );

    if (!timer) return;

    let remaining =
        parseInt(
            timer.dataset.remaining
        );

    const interval =
        setInterval(() => {

            remaining--;

            if (remaining <= 0) {

                clearInterval(
                    interval
                );

                timer.innerText =
                    'Available now';

                return;
            }

            timer.innerText =
                formatCountdown(
                    remaining
                );

        }, 1000);
}

async function loadStats() {

    try {

        const response =
            await fetch(STATS_URL);

        const data =
            await response.json();

        if (!data.success) return;

        // =====================================
        // BASIC STATS
        // =====================================

        document.getElementById(
            'balanceValue'
        ).innerText =
            `${data.balance} MWC`;

        document.getElementById(
            'rewardValue'
        ).innerText =
            `${data.reward} MWC`;

        document.getElementById(
            'cooldownValue'
        ).innerText =
            `${Math.floor(
                data.cooldown / 3600
            )} Hour`;

        document.getElementById(
            'claimsValue'
        ).innerText =
            data.total_claims;

        document.getElementById(
            'distributedValue'
        ).innerText =
            `${data.total_distributed} MWC`;

        document.getElementById(
            'uptimeValue'
        ).innerText =
            formatUptime(
                data.uptime || 0
            );

        // =====================================
        // FAUCET STATUS
        // =====================================

        const statusValue =
            document.getElementById(
                'serviceStatusValue'
            );

        if (statusValue) {

            statusValue.innerText =
                data.status || 'Unknown';
        }

        const lastUpdatedValue =
            document.getElementById(
                'lastUpdatedValue'
            );

        if (lastUpdatedValue) {

            lastUpdatedValue.innerText =
                new Date(
                    (data.last_updated || 0) * 1000
                ).toLocaleString();
        }

        // =====================================
        // TREASURY
        // =====================================

        const treasuryBalance =
            document.getElementById(
                'treasuryBalance'
            );

        if (treasuryBalance) {

            treasuryBalance.innerText =
                `${data.treasury.balance} MWC`;
        }

        const remainingClaims =
            document.getElementById(
                'remainingClaims'
            );

        if (remainingClaims) {

            remainingClaims.innerText =
                `${data.treasury.remaining_claims} Claims`;
        }

        const copyBtn = document.getElementById("copyAddressBtn");

            if (copyBtn) {

                copyBtn.addEventListener("click", () => {

                    const address =
                        document.getElementById(
                            "faucetAddress"
                        ).textContent;

                    navigator.clipboard.writeText(
                        address
                    );

                    copyBtn.textContent = "Copied!";

                    setTimeout(() => {

                        copyBtn.textContent = "Copy";

                    }, 2000);

                });

            }

        // =====================================
        // RECENT CLAIMS
        // =====================================

        const recentClaims =
            document.getElementById(
                'recentClaims'
            );

        recentClaims.innerHTML = '';

        if (
            data.recent_claims &&
            data.recent_claims.length
        ) {

            data.recent_claims.forEach(
                claim => {

                    const div =
                        document.createElement(
                            'div'
                        );

                    div.className =
                        'stat-box';

                    const shortAddress =
                        claim.address.substring(
                            0,
                            10
                        ) +
                        '...' +
                        claim.address.substring(
                            claim.address.length - 6
                        );

                    const date =
                        new Date(
                            claim.timestamp * 1000
                        );

                    div.innerHTML = `
                        <div>
                            <div class="stat-label">
                                ${shortAddress}
                            </div>

                            <div class="claim-amount">
                                ${data.reward} MWC
                            </div>

                            <div class="claim-date">
                                ${date.toLocaleString()}
                            </div>
                        </div>
                    `;

                    recentClaims.appendChild(div);
                }
            );

        } else {

            recentClaims.innerHTML = `
                <div class="stat-box">
                    <span class="stat-label">
                        No claims yet
                    </span>
                </div>
            `;
        }

        // =====================================
        // NETWORK STATS
        // =====================================

        const networkDiv =
            document.getElementById(
                'networkStats'
            );

        networkDiv.innerHTML = '';

        const network =
            data.network || {};

        const networkRows = [

            [
                'Block Height',
                network.block_height || 0
            ],

            [
                'Difficulty',
                network.difficulty || 0
            ],

            [
                'Network Hashrate',
                network.hashrate || 0
            ],

            [
                'Supply',
                `${network.supply || 0} MWC`
            ],

            [
                'Mempool TXs',
                network.mempool_txs || 0
            ]
        ];

        networkRows.forEach(row => {

            const div =
                document.createElement(
                    'div'
                );

            div.className =
                'stat-box';

            div.innerHTML = `
                <span class="stat-label">
                    ${row[0]}
                </span>

                <span class="stat-value">
                    ${row[1]}
                </span>
            `;

            networkDiv.appendChild(div);
        });

        // =====================================
        // TOP CLAIMERS
        // =====================================

        const topClaimers =
            document.getElementById(
                'topClaimers'
            );

        topClaimers.innerHTML = '';

        if (
            data.top_claimers &&
            data.top_claimers.length
        ) {

            data.top_claimers.forEach(
                user => {

                    const div =
                        document.createElement(
                            'div'
                        );

                    div.className =
                        'stat-box';

                    const shortAddress =
                        user.address.substring(
                            0,
                            10
                        ) +
                        '...' +
                        user.address.substring(
                            user.address.length - 6
                        );

                    div.innerHTML = `
                        <span class="stat-label">
                            ${shortAddress}
                        </span>

                        <span class="stat-value">
                            ${user.claims} Claims
                        </span>
                    `;

                    topClaimers.appendChild(
                        div
                    );
                }
            );

        } else {

            topClaimers.innerHTML = `
                <div class="stat-box">
                    <span class="stat-label">
                        No claim history yet
                    </span>
                </div>
            `;
        }

    } catch (err) {

        console.error(
            'STATS ERROR:',
            err
        );
    }
}

claimBtn.addEventListener(
    'click',
    async () => {

        const address =
            addressInput.value.trim();

        if (
            !isValidMWCAddress(address)
        ) {

            showStatus(
                'Invalid MinersWorldCoin address.',
                'error'
            );

            return;
        }

        claimBtn.disabled = true;

        try {

            const miningContainer =
                document.getElementById(
                    'miningContainer'
                );

            const miningStatus =
                document.getElementById(
                    'miningStatus'
                );

            miningContainer.classList.remove(
                'hidden'
            );

            // =================================================
            // REQUEST CHALLENGE
            // =================================================

            claimBtn.innerText =
                '⛏ Preparing Challenge...';

            miningStatus.className =
                'mining-status';

            miningStatus.style.display =
                'block';

            miningStatus.innerHTML =
                'Requesting challenge from faucet...';

            const challengeResponse =
                await fetch(
                    '/challenge'
                );

            const challengeData =
                await challengeResponse.json();

            // =================================================
            // MINE POW
            // =================================================

            claimBtn.innerText =
                '⛏ Mining Proof...';

            miningStatus.innerHTML = `
                <div>
                    Solving mining challenge...
                </div>

                <div class="mining-bar">
                    <div class="mining-fill"></div>
                </div>
            `;

            const solution =
                await mineChallenge(
                    challengeData.challenge,
                    challengeData.difficulty
                );

            // =================================================
            // POW ACCEPTED
            // =================================================

            claimBtn.innerText =
                '✅ Proof Accepted...';

            miningStatus.className =
                'mining-status success';

            miningStatus.style.display =
                'block';

            miningStatus.innerHTML = `
                <strong>
                    ✅ Proof Accepted
                </strong>

                <br><br>

                <div>
                    Hash:
                </div>

                <code>
                    ${solution.hash}
                </code>

                <br>

                <div>
                    Nonce:
                    ${solution.nonce.toLocaleString()}
                </div>
            `;

            await new Promise(
                r => setTimeout(
                    r,
                    750
                )
            );

            // =================================================
            // SEND CLAIM
            // =================================================

            claimBtn.innerText =
                '💰 Sending MWC...';

            const response =
                await fetch(
                    API_URL,
                    {
                        method: 'POST',

                        headers: {
                            'Content-Type':
                                'application/json'
                        },

                        body: JSON.stringify({

                            address,

                            challenge:
                                challengeData.challenge,

                            nonce:
                                solution.nonce,

                            fax_number:
                                document.getElementById(
                                    'fax_number'
                                ).value
                        })
                    }
                );

            const data =
                await response.json();

            if (data.success) {

                const txLink =
                    `https://miners-world-coin-mwc.github.io/explorer/#/transaction/${data.txid}`;

                const successHTML = `
                    Faucet claim successful!

                    <br><br>

                    Transaction ID:

                    <br><br>

                    <a
                        href="${txLink}"
                        target="_blank"
                        class="tx-link"
                    >
                        View Transaction
                    </a>

                    <br><br>

                    <code>
                        ${data.txid}
                    </code>
                `;

                showStatus(
                    successHTML,
                    'success'
                );

                saveClaimStatus(
                    successHTML,
                    'success'
                );

                loadStats();

            } else {

                let errorMessage =
                    data.error ||
                    'Claim failed.';

                if (
                    data.remaining !== undefined
                ) {

                    errorMessage = `
                        <div class="cooldown-label">
                            Next claim available in:
                        </div>

                        <div
                            id="cooldownTimer"
                            class="cooldown-timer"
                            data-remaining="${data.remaining}"
                        >
                            ${formatCountdown(
                                data.remaining
                            )}
                        </div>
                    `;
                }

                showStatus(
                    errorMessage,
                    'error'
                );

                saveClaimStatus(
                    errorMessage,
                    'error'
                );

                startCooldownTimer();
            }

        } catch (err) {

            console.error(err);

            showStatus(
                'Unable to connect to faucet backend.',
                'error'
            );

        } finally {

            const miningContainer =
                document.getElementById(
                    'miningContainer'
                );

            if (miningContainer) {

                setTimeout(() => {

                    miningContainer.classList.add(
                        'hidden'
                    );

                }, 2000);
            }

            claimBtn.disabled = false;

            claimBtn.innerText =
                'Claim Faucet';
        }
    }
);

loadSavedClaimStatus();

loadStats();

setInterval(
    loadStats,
    30000
);
"""
Bitcoin Core's coin selection algorithms, ported to Python for the simulator.
Every module of this package is part of the port, under the MIT licence.

Followed: Bitcoin Core v29.0, src/wallet/coinselection.cpp and the parts of
src/wallet/spend.cpp that set the parameters and choose between results
(https://github.com/bitcoin/bitcoin/tree/v29.0/src/wallet). Bitcoin Core is
Copyright (c) 2009-2025 The Bitcoin Core developers and Copyright (c) 2009-2025
Bitcoin Developers, under the MIT licence in simulation/COPYING-bitcoin-core,
which this port keeps. Each module names the C++ file it follows, each function
the C++ function, and keeps its control flow, so the two can be read side by
side.

Units are Core's: amounts in sats, sizes in vbytes, weights in weight units and
fee rates in sat/kvB, as in CFeeRate.

Where this differs from Core, on purpose:
  - every output group holds one UTXO (no -avoidpartialspends grouping);
  - randomness comes from a seeded random.Random instead of FastRandomContext,
    so a run can be replayed;
  - every coin is confirmed, so there are no ancestor bump fees;
  - fees are never subtracted from the recipient's amount.
"""

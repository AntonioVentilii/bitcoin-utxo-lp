import time

from bitcoin_utxo_lp import (
    UTXO,
    BatchCoinSelectionModel,
    BatchSelectionParams,
    Payment,
    SimpleMILPSolver,
)


def main() -> None:
    # An exchange paying four withdrawals at once from its hot wallet.
    utxos = [
        UTXO(txid="a" * 64, vout=0, value_sats=1_150_000, input_vbytes=57.5),  # P2TR
        UTXO(txid="b" * 64, vout=1, value_sats=640_000, input_vbytes=67.75),  # P2WPKH
        UTXO(txid="c" * 64, vout=0, value_sats=310_000, input_vbytes=67.75),
        UTXO(txid="d" * 64, vout=2, value_sats=152_000, input_vbytes=57.5),
        UTXO(txid="e" * 64, vout=1, value_sats=64_000, input_vbytes=67.75),
    ]

    params = BatchSelectionParams(
        payments=[
            Payment(amount_sats=150_000, output_vbytes=31.0),  # to a P2WPKH address
            Payment(amount_sats=420_000, output_vbytes=43.0),  # to a P2TR address
            Payment(amount_sats=75_000, output_vbytes=31.0),
            Payment(amount_sats=260_000, output_vbytes=32.0),  # to a P2SH address
        ],
        fee_rate_sat_per_vb=12.3,
        min_change_sats=546,
        base_overhead_vbytes=10.5,  # segwit
        change_output_vbytes=31.0,
    )

    model = BatchCoinSelectionModel(utxos=utxos, params=params)
    solver = SimpleMILPSolver(time_limit_seconds=5)

    start = time.perf_counter()
    result = solver.solve(model)
    elapsed = time.perf_counter() - start

    print("Selected UTXOs:")
    for u in result.selected:
        print(f"  - {u.txid[:8]}...:{u.vout}  value={u.value_sats} sats")

    print()
    print("Paid (sats):", sum(p.amount_sats for p in params.payments))
    print("Fee (sats):", result.fee_sats)
    print("Change (sats):", result.change_sats)
    print("Tx size (vB):", result.tx_vbytes)
    print("Proven optimal:", result.is_optimal)
    print(f"Solve time: {elapsed:.3f}s")


if __name__ == "__main__":
    main()

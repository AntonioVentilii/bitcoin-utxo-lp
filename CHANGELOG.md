# Changelog

## [0.2.2](https://github.com/AntonioVentilii/bitcoin-utxo-lp/compare/v0.2.1...v0.2.2) (2026-12-06)


### Documentation

* **ai:** keep the code standard in this repository ([#45](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/45)) ([63b4f75](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/63b4f756f6f864444d3f1e94e8aec3544bfe46ac))

## [0.2.1](https://github.com/AntonioVentilii/bitcoin-utxo-lp/compare/v0.2.0...v0.2.1) (2026-12-06)


### Documentation

* add a Colab notebook to try the library in the browser ([#42](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/42)) ([16ef8aa](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/16ef8aacc36e7dd63479d4687373d79b1fedb294))


### Build System

* license under the Business Source License 1.1 and complete the PyPI metadata ([#41](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/41)) ([552ffd5](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/552ffd5392e6a91200865980f3616a2e3cad2906))


### Miscellaneous Chores

* add a Sponsor button ([#44](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/44)) ([0e6f1a3](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/0e6f1a3e4a44e14eec150d60a20afad0952d2ff4))

## [0.2.0](https://github.com/AntonioVentilii/bitcoin-utxo-lp/compare/v0.1.0...v0.2.0) (2026-12-06)


### Features

* add a coin selection model that minimises Bitcoin Core's waste metric ([9ef00cc](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/9ef00cc13a5522eabe2d007650583a86b7a85aa2))
* pay several recipients in one transaction ([71cf9cc](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/71cf9cc3c905fbbfedd232cb06883fa96d5381d1))
* report whether the selection is proven optimal ([e8c0638](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/e8c063874b80a87e6e2cea420f1c19388139b835))


### Bug Fixes

* fall back to a greedy seed when CBC finds none in time ([ba57641](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/ba5764117b0e0853a0db1a894b856e14a840c4f0))
* keep the fee solver exact on large wallets ([6755978](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/6755978d2aee8301a917b98bb4e47cf5563d782c))
* keep the waste solver exact on large wallets ([c3c82bc](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/c3c82bca62057892e90dcadf4d449344d689cd33))
* solve fractional fee rates instead of reporting them infeasible ([f87fa96](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/f87fa96bca9e837cf50c2ec2c961e204cc58b2d3))


### Dependencies

* bump hypothesis from 6.150.2 to 6.170.27 ([#37](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/37)) ([788c629](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/788c6290461bd5f58e177c13c9df4adee0ee26c7))
* bump pandas-stubs from 2.3.3.260113 to 3.1.2.261202 ([#39](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/39)) ([4a00625](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/4a00625e048b00b7d856bfa6fe73c5da3c1cbade))
* bump pytest from 8.4.2 to 9.0.2 ([73a2b53](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/73a2b5318095090b5d7d5e59efdbfc42e389c641))
* bump ruff from 0.12.12 to 0.14.13 ([ad6aa86](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/ad6aa8675e3b9473e96dc1cda87db54e19991c28))
* bump the pip group with 5 updates ([cc6c11f](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/cc6c11f48fd4b5aaa44295d09591b2f28aef3911))
* bump types-requests from 2.32.4.20260107 to 2.33.0.20261030 ([#38](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/38)) ([10a2a1e](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/10a2a1e038c058ea1f356de1177dda89a152d8ef))


### Documentation

* add agent docs (AGENTS.md and docs/ai) ([fc04652](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/fc04652d5e802d4c548e4a7cd92c5455e1e180dd))
* make the README match the code ([6aa28eb](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/6aa28eba7938b2475ffa5f09b27c1b9ea8e8eca3))
* rewrite the README as the library's front page ([3de9782](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/3de9782be9b2891e4d003f853952a7159e5a2f0a))


### Continuous Integration

* bump actions/checkout from 6 to 7 ([#34](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/34)) ([74402c9](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/74402c9a33461d39e40f86c51ccc9b601d164cf0))
* bump actions/create-github-app-token from 3.2.0 to 3.4.0 ([#35](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/35)) ([000f484](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/000f4848e4daf549805b319d261dc51b7aff7d15))
* bump actions/setup-python from 6 to 7 ([#36](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/36)) ([1e274d9](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/1e274d958a405480d26cab9b04952b952630ce75))
* release with release-please ([#32](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/32)) ([ebb5373](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/ebb53738d635b192836b78fc772234cd6c82fe77))
* run the local gates in CI ([33c2e9d](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/33c2e9d487ada8acf2441689cb48d307811f216b))


### Tests

* **simulation:** keep the waste MILP's change decision in the simulator ([cd5baba](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/cd5baba2fe5989172e575d15cf5d96707cb743a2))
* **simulation:** port Bitcoin Core's coin selection algorithms for a simulator ([fa7e302](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/fa7e302076f31025b8d6f2788e2ecc26497d29f2))
* **simulation:** run the waste model in the coin selection simulator ([31dc47c](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/31dc47c8c661bdea3abd5d13d762f7c9c7c5f499))
* **simulation:** save three years of historical fee rates for the simulator ([c45e08f](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/c45e08ff8a24ff27fedf9e7cef3baf3b493a0ba9))
* **simulation:** simulate coin selection algorithms over a payment history ([b5fe342](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/b5fe34264da395ee272a95453524980387106b94))

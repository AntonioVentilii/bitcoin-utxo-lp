# Changelog

## [0.2.2](https://github.com/AntonioVentilii/bitcoin-utxo-lp/compare/v0.2.1...v0.2.2) (2026-12-13)


### Features

* read saved cases files with load_cases ([#75](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/75)) ([a11f550](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/a11f5503eb94d689c1491df9d8bb8f2b8c4602c5))


### Code Refactoring

* **canister:** one UTXO record for the query's input and output ([#79](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/79)) ([678b824](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/678b82438597631bf33b06d1a242e14fcbd3c7fc))
* **model:** read the fee rate from params where it is used once ([#70](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/70)) ([7e629cb](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/7e629cb3f4c7056665c990b27f59e22d6fc76aa6))
* **simulation:** derive the fee rate CSV's columns from FeeRatePoint ([#53](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/53)) ([27b9c69](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/27b9c69b6134be11ef3215e3b8a7adf1ce078686))
* **simulation:** split simulator.py into selectors, transactions and the wallet ([#58](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/58)) ([ada6a58](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/ada6a588cac7caff3681852f8817c9757935e8b8))
* **simulation:** split the Bitcoin Core port into a coinselection package ([#73](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/73)) ([e02951e](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/e02951e3c23767191b916d6c36f6baaa9cb3b2b9))
* **solver:** build SimpleMILPSolver's result straight from the rounded figures ([#50](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/50)) ([46c7970](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/46c7970e68805d415d3092f5430a6d6f8edc3bcf))
* state that every zip pairs sequences of the same length ([#55](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/55)) ([c1e4b37](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/c1e4b3757e306ae6fa8211fd9d9bac7cb09657e8))
* **types:** name the two problem shapes the models build ([#61](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/61)) ([339cd73](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/339cd73b496174db83e68ab3e149577f499cadee))
* **types:** remove the unused total_input_vbytes ([#52](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/52)) ([18bc2db](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/18bc2dbfa2f28e9871a98efc65e32b14c44d597b))
* **waste:** take the fee alone from one helper ([#60](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/60)) ([a1dbe5c](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/a1dbe5cf483700daf80844e4397fa7860b195e16))


### Documentation

* **ai:** document the quality gate ([#54](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/54)) ([6d28cbf](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/6d28cbf5ae354a9dcfd1227b4f7afc899a0f7099))
* **ai:** keep the code standard in this repository ([#45](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/45)) ([63b4f75](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/63b4f756f6f864444d3f1e94e8aec3544bfe46ac))
* **ai:** name checks-pass as the check main requires ([#59](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/59)) ([96d89d0](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/96d89d0054f19993c2ee2550a2bd0b27229b809d))
* **ai:** point the file and line references at today's code ([#47](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/47)) ([2a8a9b8](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/2a8a9b879a5f28e7649656e597ae8d2cf2b615cb))
* **ai:** point the selectors.py references at today's lines ([#77](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/77)) ([57e05f4](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/57e05f40c028d600970fc8c41e91eec029de8094))
* name make gate among the README's local gates ([#67](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/67)) ([1dbff54](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/1dbff54382544cd74715467806c4677d92ce3437))
* name TxSizing's fields and what evaluate_fee_and_vbytes returns in their docstrings ([#51](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/51)) ([6c7a7e1](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/6c7a7e1a64646ae7706af2e1e7d4816574b05870))


### Continuous Integration

* add a quality gate at today's baseline: ruff limits, duplicates, file length ([#48](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/48)) ([da147e3](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/da147e32036afc9d0eaa089cde5df6d105b2d04a))
* add the checks-pass job that waits on every CI job ([#49](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/49)) ([c310586](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/c3105862454d75d73deffda7370674fdfabe72f7))
* lower the jscpd threshold to today's 3.03% ([#56](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/56)) ([b72543e](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/b72543ed90aba37393d0226a7dd008805aee70e5))


### Tests

* **model:** return the hand-worked cases without naming them first ([#71](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/71)) ([db1aa1f](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/db1aa1fb48e6304e8ae512474580e8e645f3b5a2))
* **model:** share the hand-worked cases instead of copying them ([#62](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/62)) ([085aa98](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/085aa980b357c9eef901fbd5112b294ff869b022))
* **optimality:** find the least waste and solve the waste model in one place ([#64](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/64)) ([f7a79a2](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/f7a79a217ad8adf673a01a08f95c9680f5e0b155))
* **optimality:** give the waste solver's exhaustive tests their own file ([#72](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/72)) ([0096947](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/00969474184c57d396722bcf26d88d519e9c7e17))
* **optimality:** pass each case CBC once got wrong as its SelectionParams ([#68](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/68)) ([e96f1d6](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/e96f1d6ca51925eb5056ce1dac786c17231281a5))
* **simulation:** build the 68 vB coin pools in one helper ([#65](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/65)) ([fd1f3ab](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/fd1f3abaa40f62bec6a36576c52870f608ae19a9))
* **simulation:** move the every-subset checks of BnB and CoinGrinder to their own file ([#69](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/69)) ([a970fec](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/a970fec7d92817764bbae8638919e3f3a5ebec18))
* take the 10 / 31 / 31 sizing from _default_sizing everywhere ([#63](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/63)) ([c4105f9](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/c4105f901c368f98d31d25c204553e7baf678ff8))
* **utils:** split the case generator into one case and its UTXOs ([#66](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/66)) ([2e930d0](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/2e930d08e9bdc1d1ae6c3bec3e9d0791b0ee8101))
* **waste:** set up the two-input wallet in one place ([#78](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/78)) ([04c6382](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/04c63823cc8051f0613f1b5884144849acac1731))
* **waste:** word the waste arithmetic so it does not read as commented-out code ([#57](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/57)) ([d5713bf](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/d5713bffbbec0f9b65c927b815f0a170933e06f1))


### Miscellaneous Chores

* **canister:** remove the Kybra template's storage and message endpoints ([#76](https://github.com/AntonioVentilii/bitcoin-utxo-lp/issues/76)) ([eecab4b](https://github.com/AntonioVentilii/bitcoin-utxo-lp/commit/eecab4b6b34ef9a04c7d51231d7ee37340300755))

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

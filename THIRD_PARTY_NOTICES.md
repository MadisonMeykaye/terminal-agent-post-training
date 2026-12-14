# Attribution and licensing

The repository license covers project-authored code and documentation. It does not relicense upstream datasets, benchmark tasks, model weights, or framework code. Full datasets and model weights are not redistributed here.

| Component | Upstream | Recorded revision / terms |
|---|---|---|
| Base model | [Qwen/Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B) | `1cfa9a7208912126459214e8b04321603b3df60c`; consult model card |
| NVIDIA data | [Nemotron-Terminal-Corpus](https://huggingface.co/datasets/nvidia/Nemotron-Terminal-Corpus) | `67a3e039a1b07079c04dcf9d0d03fc5798e24fd9`; CC BY 4.0 |
| TMax data | [allenai/tmax-sft](https://huggingface.co/datasets/allenai/tmax-sft) | `9d6ab7471ffa2884b2ef0cd2b7e5e22a027ff1b4`; dataset card: ODC-BY; respect original component terms |
| SFT framework | [SkyRL](https://github.com/skyrl-project/SkyRL) | Native SFT/FSDP2 plus project callbacks; framework is not vendored |
| Preference training | [TRL](https://github.com/huggingface/trl) | Recorded environment `trl==1.19.0`; native sigmoid and SFT losses |
| Runtime | [Harbor](https://github.com/harbor-framework/harbor) | Terminus2 parser/session and task verifier; upstream distribution required |
| Inference | [vLLM](https://github.com/vllm-project/vllm) | Recorded environment `vllm==0.33.0` |
| Evaluation tasks | TBLite / Endless Terminal | Results and project-authored failure analyses published here; task assets not bundled |

The Qwen chat template snapshot is distributed as model-associated configuration; upstream model terms apply. Historical scripts import framework APIs rather than distributing their implementations. Data construction prompts and filtering decisions are local engineering choices, not claims made by the upstream dataset authors.

External method references:

- [Direct Preference Optimization](https://arxiv.org/abs/2305.18290).
- [TRL DPOTrainer / mixed loss documentation](https://huggingface.co/docs/trl/dpo_trainer).
- [Unlikelihood training](https://github.com/facebookresearch/unlikelihood_training), considered during method selection.
- [DITTO](https://github.com/Jxu-Thu/DITTO), considered during repetition analysis.
- [TMax training recipe](https://github.com/hamishivi/tmax/blob/6d3d606/training/open-instruct/scripts/tmax/SFT/sft_qwen3_8b_small.sh), used as a reference rather than copied as an optimal local configuration.
- [vLLM reproducibility](https://docs.vllm.ai/en/stable/usage/reproducibility/), motivating alignment of serving conditions.

"""tail_loss (scripts/sft_train.py) must equal the model's own loss over the trained span: checked on a tiny random
Qwen3 so the test runs on CPU."""
import importlib.util
import pathlib

import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")
pytest.importorskip("peft")

spec = importlib.util.spec_from_file_location("sft_train", pathlib.Path(__file__).resolve().parents[1] / "scripts" / "sft_train.py")
sft_train = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sft_train)


def test_tail_loss_matches_full_loss_on_the_target_span():
    cfg = transformers.Qwen3Config(vocab_size=64, hidden_size=32, intermediate_size=48, num_hidden_layers=2,
                                   num_attention_heads=4, num_key_value_heads=2, max_position_embeddings=128)
    torch.manual_seed(0)
    model = transformers.Qwen3ForCausalLM(cfg).eval()
    ids = torch.randint(0, 64, (1, 20))
    labels = ids.clone()
    labels[:, :12] = -100          # the prompt is not trained on
    full = model(input_ids=ids, labels=labels).loss
    tail = sft_train.tail_loss(model, ids, labels)
    assert torch.allclose(full, tail, atol=1e-5), (full.item(), tail.item())

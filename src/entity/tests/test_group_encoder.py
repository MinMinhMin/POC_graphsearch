import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.entity.grouping import encoder, inputs
from src.entity.grouping.inputs import Item

WORDS = ["query:", "[M]", "[/M]", "Tiêu", "đề:", "Cùng", "dòng:", "|", "An", "Bình", "Chi", "gặp", "ở", "Huế", "hát",
         "rất", "hay", "và", ","]


def item(name, sentences=(), others=(), title=None, record="r", number=1):
    marked = tuple((sentence, tuple(spans)) for sentence, spans in sentences)
    return Item(f"{record}~p{number}", record, name, title or name, tuple(others), marked, "")


def said(sentence, name):
    start = sentence.index(name)
    return sentence, [(start, start + len(name))]


def tiny_model(directory):
    """Bộ mã hóa XLM-R rất nhỏ, tokenizer tách theo khoảng trắng; đủ để chạy đường thật không cần tải gì."""
    import torch
    from tokenizers import Tokenizer, models, pre_tokenizers, processors
    from transformers import PreTrainedTokenizerFast, XLMRobertaConfig, XLMRobertaModel
    vocabulary = {word: i for i, word in enumerate(["<s>", "<pad>", "</s>", "<unk>", *WORDS])
                  if word not in (encoder.inputs.OPEN, encoder.inputs.CLOSE)}
    vocabulary = {word: i for i, word in enumerate(vocabulary)}
    backend = Tokenizer(models.WordLevel(vocabulary, unk_token="<unk>"))
    backend.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    backend.post_processor = processors.TemplateProcessing(
        single="<s> $A </s>", special_tokens=[("<s>", vocabulary["<s>"]), ("</s>", vocabulary["</s>"])])
    tokenizer = PreTrainedTokenizerFast(tokenizer_object=backend, bos_token="<s>", eos_token="</s>",
                                        unk_token="<unk>", pad_token="<pad>")
    tokenizer.save_pretrained(directory)
    torch.manual_seed(0)
    config = XLMRobertaConfig(vocab_size=len(vocabulary), hidden_size=16, num_hidden_layers=1,
                              num_attention_heads=2, intermediate_size=32, max_position_embeddings=80,
                              pad_token_id=vocabulary["<pad>"])
    XLMRobertaModel(config, add_pooling_layer=False).save_pretrained(directory, safe_serialization=True)


class Written(unittest.TestCase):
    def test_without_markers_every_name_position_is_returned(self):
        person = item("An", [said("Bình gặp An ở Huế", "An")], others=("Bình",), title="Chi")
        text, spans = encoder.written(person, markers=False)
        self.assertEqual(text, "An | Tiêu đề: Chi | Cùng dòng: Bình | Bình gặp An ở Huế")
        self.assertEqual([text[a:b] for a, b in spans], ["An", "An"])
        self.assertEqual(encoder.written(person, markers=True)[0], inputs.render(person))

    def test_long_input_loses_last_sentences_then_companions_but_keeps_the_marked_name(self):
        first = said("An hát rất hay ở Huế và Huế", "An")
        person = item("An", [first, said("Chi gặp An", "An"), said("An hát", "An")], others=("Bình", "Chi"))
        count = lambda value: len(value.split())
        whole = count(inputs.render(person))
        self.assertEqual(encoder.fit(person, count, whole), person)
        shorter = encoder.fit(person, count, whole - 1)
        self.assertEqual((len(shorter.sentences), shorter.others), (2, ("Bình", "Chi")))
        tight = encoder.fit(person, count, 16)
        self.assertEqual(len(tight.sentences), 1)
        self.assertLessEqual(count(inputs.render(tight)), 16)
        tiny = encoder.fit(person, count, 12)
        self.assertEqual(tiny.others, ())
        self.assertLessEqual(count(inputs.render(tiny)), 12)
        self.assertIn("[M] An [/M] hát", inputs.render(tiny))

    def test_a_name_far_into_a_long_sentence_stays_in_the_window(self):
        sentence = " ".join(["Huế"] * 40) + " An hát " + " ".join(["hay"] * 40)
        person = item("An", [said(sentence, "An")])
        count = lambda value: len(value.split())
        cut = encoder.fit(person, count, 20)
        self.assertLessEqual(count(inputs.render(cut)), 20)
        (kept, spans), = cut.sentences
        self.assertEqual([kept[a:b] for a, b in spans], ["An"])

    def test_name_tokens_are_those_overlapping_a_name_position(self):
        offsets = [(0, 0), (0, 2), (3, 4), (4, 9), (9, 11), (0, 0)]
        self.assertEqual(encoder.name_tokens(offsets, [(0, 2), (5, 9)]), [False, True, False, True, False, False])


class Encode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        tiny_model(Path(cls.directory.name))
        cls.people = [item("An", [said("An hát rất hay", "An")], record="a"),
                      item("Bình", [said("Chi gặp Bình ở Huế và Chi hát", "Bình")], others=("Chi",), record="b"),
                      item("Chi", record="c")]

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def encode(self, mode, people, **options):
        return encoder.Encoder(mode, self.directory.name, device="cpu", **options).encode(people)

    def test_vectors_have_unit_length_keep_the_order_and_do_not_depend_on_the_batch(self):
        for mode in encoder.MODES:
            together = self.encode(mode, self.people, batch=3)
            self.assertEqual((together.shape, together.dtype), ((3, 16), np.float32))
            np.testing.assert_allclose(np.linalg.norm(together, axis=1), 1.0, rtol=1e-5)
            for index, person in enumerate(self.people):
                np.testing.assert_allclose(self.encode(mode, [person])[0], together[index], atol=1e-5, err_msg=mode)

    def test_the_modes_read_different_parts(self):
        mean, span, marked = (self.encode(mode, self.people) for mode in ("mean", "span", "marked"))
        self.assertFalse(np.allclose(mean, span))
        self.assertFalse(np.allclose(mean, marked))
        at_marks = self.encode("marked", self.people, pooling="mark")
        self.assertFalse(np.allclose(marked, at_marks))

    def test_weights_stay_in_full_precision_when_asked(self):
        import torch
        if not torch.cuda.is_available():
            self.skipTest("không có GPU")
        types = [next(encoder.Encoder("mean", self.directory.name, device="cuda", **options).net.parameters()).dtype
                 for options in ({}, {"half": False})]
        self.assertEqual(types, [torch.float16, torch.float32])

    def test_nothing_to_encode(self):
        self.assertEqual(self.encode("mean", []).shape, (0, 16))

    def test_input_longer_than_the_model_window_is_cut(self):
        long = item("An", [said("An " + " ".join(["hát"] * 200), "An")])
        self.assertEqual(self.encode("span", [long], max_length=32).shape, (1, 16))


if __name__ == "__main__":
    unittest.main()

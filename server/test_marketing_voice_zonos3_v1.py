import tempfile
import unittest
from pathlib import Path
from array import array
from marketing_voice_zonos3_v1 import words, splice, write_wav, audio, Settings, spoken_text, render_pronunciation, replace_rule, saved_rules, stress_rule, delivery_filters, pcm_metrics, checked_word_splice, word_take_text, word_frame_limit, require_word_eos

class VoiceTests(unittest.TestCase):
    def test_exact_splice(self):
        sr=44100
        src=array("h", [100]*2000).tobytes()
        repl=array("h", [500]*400).tobytes()
        out=splice(src,repl,500,900,sr)
        self.assertEqual(len(out),len(src))
        self.assertEqual(out[:1000],src[:1000])
        self.assertEqual(out[1800:],src[1800:])
        self.assertNotEqual(out[1000:1800],src[1000:1800])
    def test_reject_bad_length(self):
        with self.assertRaises(ValueError):
            splice(b"\0"*20,b"\0"*2,1,3,44100)
    def test_word_offsets(self):
        self.assertEqual(words("Так, п’ять слів."),[("так",0,3),("п'ять",5,10),("слів",11,15)])
    def test_wav_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.wav"
            data=b"\0"*8820
            write_wav(p,44100,data)
            self.assertEqual(audio(p),(44100,data))
    def test_pronunciation_exact_occurrence(self):
        text = "Замок, замок."
        rule = {"start":7,"end":12,"word":"замок","pronunciation":{"mode":"text","value":"замо́к"}}
        self.assertEqual(spoken_text(text,[rule]),"Замок, замо́к.")
        self.assertEqual(saved_rules({"text":text,"pronunciations":[rule]},"Інший текст"),[])
        with self.assertRaises(ValueError):
            spoken_text("Замок, слово.",[rule])
    def test_ipa_group(self):
        self.assertEqual(render_pronunciation({"mode":"ipa","value":"zamok"}),"\ue000zamok\ue001")
        with self.assertRaises(ValueError):
            render_pronunciation({"mode":"ipa","value":"zaˈmok"})
    def test_remember_rule(self):
        patch={"start":0,"end":5,"word":"замок","pronunciation":{"mode":"text","value":"за́мок"}}
        rules=replace_rule([],patch)
        self.assertEqual(len(rules),1)
        self.assertEqual(replace_rule(rules,{**patch,"pronunciation":None}),[])
    def test_stress_methods(self):
        text = "Яке запитання?"
        for method,expected in [("acute","Яке́"),("acoustic","Яке")]:
            rule=stress_rule(text,{"start":0,"end":3,"vowel":2,"method":method})
            self.assertEqual(spoken_text(text,[rule]),expected+" запитання?")
            self.assertEqual(replace_rule([],rule)[0]["stress"]["vowel"],2)
        with self.assertRaises(ValueError):
            stress_rule(text,{"start":0,"end":3,"vowel":1})
        with self.assertRaises(ValueError):
            stress_rule(text,{"start":0,"end":2,"vowel":0})
    def test_delivery_filters(self):
        metrics={"rms":.025,"peak":.2}
        self.assertEqual(delivery_filters(Settings(),metrics),[])
        f=delivery_filters(Settings(speed=1.3,loudness=1,dynamics=100),metrics)
        self.assertEqual(f[0],"atempo=1.30000")
        self.assertIn("threshold=0.017500:ratio=4.0000",f[1])
        self.assertEqual(f[2],"volume=6.0000dB")
        self.assertEqual(delivery_filters(Settings(loudness=-1),metrics),["volume=-6.0000dB"])
    def test_word_splice_rejects_bad_boundaries(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"invalid_word_boundaries"):
                checked_word_splice(b"\0"*100,b"\0"*100,0,100,0,50,44100,Path(d))
    def test_word_splice_evidence(self):
        sr=44100
        src=array("h",[100]*6000).tobytes()
        take=array("h",[500]*3000).tobytes()
        with tempfile.TemporaryDirectory() as d:
            result,evidence=checked_word_splice(src,take,1000,4000,0,3000,sr,Path(d))
            self.assertEqual(result[:2000],src[:2000])
            self.assertEqual(result[8000:],src[8000:])
            self.assertEqual(len(result),len(src))
            self.assertTrue(evidence["outside_word_unchanged"])
            self.assertGreater(evidence["changed_samples"],0)
            with self.assertRaisesRegex(ValueError,"word_audio_identical"):
                checked_word_splice(src,src,1000,4000,1000,4000,sr,Path(d))
    def test_isolated_word_prompt(self):
        phrase = "Яке запитання ви ставите?"
        self.assertEqual(word_take_text(phrase,0,3),("Яке","Яке"))
        for method,expected in [("acute","Яке́"),("acoustic","Яке")]:
            rule=stress_rule(phrase,{"start":0,"end":3,"vowel":2,"method":method})
            self.assertEqual(word_take_text(phrase,0,3,rule["pronunciation"]),("Яке",expected))
        self.assertEqual(word_take_text(phrase,4,13),("запитання","запитання"))
        with self.assertRaises(ValueError):
            word_take_text(phrase,0,2)
    def test_word_generation_limits(self):
        self.assertEqual(word_frame_limit("Яке"),38)
        self.assertEqual(word_frame_limit("а"*16),96)
        self.assertEqual(word_frame_limit("подумки","\ue000poːdumkɪ\ue001"),56)
        self.assertEqual(word_frame_limit("а"),32)
        self.assertEqual(require_word_eos(b"tts: 32 frames, eos_frame=24",56),
                         {"generated_frames":32,"eos_frame":24,"max_frames":56})
        for log in (b"tts: 96 frames, eos_frame=-1",b"tts: 96 frames, eos_frame=96",b""):
            with self.assertRaisesRegex(ValueError,"word_generation_no_eos"):
                require_word_eos(log,96)
    def test_legacy_stress_rules_are_not_replayed(self):
        text="Яке запитання?"
        meta={"text":text,"pronunciations":[{"stress":{"method":"uppercase"}},{"stress":{"method":"lengthen"}}]}
        self.assertEqual(saved_rules(meta,text),[])
    def test_acoustic_stress_keeps_spelling(self):
        rule=stress_rule("Яке запитання?",{"start":0,"end":3,"vowel":2,"method":"acoustic"})
        self.assertEqual(rule["pronunciation"]["value"],"Яке")
    def test_defaults(self):
        self.assertEqual(Settings().similarity,2.4)
        self.assertEqual(Settings().speed,1)
    def test_alignment_uses_original_backing_after_montage(self):
        from unittest.mock import patch
        from marketing_voice_zonos3_v1 import selected_word_bounds
        meta={"asset_id":"b"*32,"text":"Яке слово","duration":1,"montage":{"base_asset_id":"a"*32,"clips":[]}}
        intervals=[{"start":0,"end":3,"a":0,"b":10000,"probability":.9},{"start":4,"end":9,"a":12000,"b":24000,"probability":.9}]
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d)
            with patch("marketing_voice_zonos3_v1.align",return_value=intervals) as aligner:
                result=selected_word_bounds(directory,meta,4,9)
                self.assertEqual(result["start"],12000/44100)
                aligner.assert_called_once_with(directory/("a"*32+".wav"),meta["text"],timeout=90)
                selected_word_bounds(directory,meta,0,3)
                self.assertEqual(aligner.call_count,1)
    def test_direct_montage_preserves_outside_pcm(self):
        from marketing_voice_zonos3_v1 import compose_voice_montage
        sr=44100
        base=array("h",[100]*12000).tobytes()
        take=array("h",[800]*3000).tobytes()
        clip={"cut_start":4000,"cut_end":7000,"position":4000,"length":3000,"source_start":0,"source_end":3000,"source_id":"take"}
        with tempfile.TemporaryDirectory() as d:
            result=compose_voice_montage(base,[clip],lambda _:take,sr,Path(d))
        self.assertEqual(result[:8000],base[:8000])
        self.assertEqual(result[14000:],base[14000:])
        self.assertNotEqual(result[8000:14000],base[8000:14000])
    def test_optional_vowel_failure_preserves_take(self):
        from unittest.mock import patch
        from marketing_voice_zonos3_v1 import apply_optional_vowel_duration
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"take.wav"
            pcm=array("h",[100]*12000).tobytes()
            write_wav(path,44100,pcm)
            engine={}
            with patch("marketing_voice_zonos3_v1.apply_selected_vowel_duration",side_effect=ValueError("vowel_alignment_uncertain")):
                apply_optional_vowel_duration(path,"Яке",2,1.25,engine)
            self.assertEqual(audio(path)[1],pcm)
            self.assertFalse(engine["vowel_duration_warning"]["applied"])
            self.assertEqual(engine["vowel_duration_warning"]["requested_factor"],1.25)
            self.assertNotIn("vowel_duration",engine)
            self.assertEqual(engine["output"]["pcm_sha256"],pcm_metrics(path)["pcm_sha256"])
    def test_optional_vowel_success_reports_evidence(self):
        from unittest.mock import patch
        from marketing_voice_zonos3_v1 import apply_optional_vowel_duration
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"take.wav"
            write_wav(path,44100,array("h",[100]*12000).tobytes())
            engine={}
            evidence={"letter":"е","actual_duration_factor":1.25}
            with patch("marketing_voice_zonos3_v1.apply_selected_vowel_duration",return_value=evidence) as apply:
                apply_optional_vowel_duration(path,"Яке",2,1.25,engine)
            apply.assert_called_once_with(path,"Яке",2,1.25)
            self.assertEqual(engine["vowel_duration"],evidence)
            self.assertNotIn("vowel_duration_warning",engine)
    def test_deterministic_word_template_and_vowel_stretch(self):
        import numpy as np
        from marketing_voice_acoustic_v1 import locate_word, stretch_vowel
        sr=44100
        def tone(f,n):
            x=np.arange(n)/sr
            return (4000*np.sin(2*np.pi*f*x)+1700*np.sin(2*np.pi*2*f*x)).astype("<i2")
        take=np.concatenate([tone(220,5000),tone(460,5000),tone(330,5000)])
        original=np.concatenate([tone(800,12000),take,tone(1100,15000)])
        match=locate_word(original.tobytes(),take.tobytes(),1,3,.45)
        self.assertLess(abs(match["a"]-12000),1764)
        pcm=original.tobytes()
        out,factor=stretch_vowel(pcm,12000,17000,1.25)
        self.assertEqual(len(out)-len(pcm),2500)
        self.assertAlmostEqual(factor,1.25)
        self.assertEqual(out[:24000],pcm[:24000])
        self.assertEqual(out[36500:],pcm[34000:])
    def test_acoustic_stress_changes_relative_prominence_at_100_percent(self):
        import numpy as np
        from marketing_voice_acoustic_v1 import stress_prominence
        sr=44100
        x=np.arange(6000)/sr
        v=(3000*np.sin(2*np.pi*180*x)).astype("<i2")
        pcm=np.concatenate([v,np.zeros(3000,dtype="<i2"),v]).tobytes()
        intervals={1:(0,6000),3:(9000,15000)}
        result,e=stress_prominence(pcm,intervals,3,1.)
        self.assertEqual(len(result),len(pcm))
        self.assertEqual(result[12000:18000],pcm[12000:18000])
        self.assertGreater(e["relative_rms_db_after"],e["relative_rms_db_before"]+3)
        self.assertNotEqual(result,pcm)
        other,e2=stress_prominence(pcm,intervals,1,1.25)
        self.assertEqual(len(other)-len(pcm),3000)
        self.assertGreater(e2["relative_rms_db_after"],e2["relative_rms_db_before"]+3)
    def test_native_ukrainian_ipa_selected_vowels(self):
        from marketing_voice_zonos3_v1 import ukrainian_lengthened_ipa
        for index,expected in [(1,"poːdumkɪ"),(3,"poduːmkɪ"),(6,"podumkɪː")]:
            result=ukrainian_lengthened_ipa("подумки",index,"podˈumkɪ")
            self.assertEqual(result["ipa"],expected)
            self.assertEqual(result["base_ipa"],"podumkɪ")
        with self.assertRaisesRegex(ValueError,"ukrainian_vowel_mapping_uncertain"):
            ukrainian_lengthened_ipa("подумки",1,"pod")
    def test_insert_interval_exact_samples_and_free_gap(self):
        from marketing_voice_zonos3_v1 import montage_insert_interval
        self.assertEqual(montage_insert_interval(9000,2001,10000,[]),(7999,10000,True))
        self.assertEqual(montage_insert_interval(0,2001,10000,[]),(0,2001,False))
        clips=[{"position":3000,"length":2000,"cut_start":3000,"cut_end":5000}]
        self.assertEqual(montage_insert_interval(4000,2001,10000,clips),(5000,7001,True))
        with self.assertRaisesRegex(ValueError,"word_clip_no_free_interval"):
            montage_insert_interval(4000,6000,10000,clips)
if __name__=="__main__":
    unittest.main()

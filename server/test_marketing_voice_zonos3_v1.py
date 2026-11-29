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
        self.assertEqual(word_frame_limit("Яке"),28)
        self.assertEqual(word_frame_limit("а"*16),65)
        self.assertEqual(word_frame_limit("подумки","\ue000poːdumkɪ\ue001"),36)
        self.assertEqual(word_frame_limit("а"),24)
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
    def test_capped_word_can_be_auditioned(self):
        from marketing_voice_zonos3_v1 import word_decode_report
        self.assertFalse(word_decode_report(b"tts: 75 frames, eos_frame=-1",75)["complete"])
        self.assertEqual(word_decode_report(b"",75)["warning"],"word_eos_telemetry_missing")
        self.assertTrue(word_decode_report(b"tts: 60 frames, eos_frame=54",75)["complete"])
    def test_pitch_fallback_compensates_duration(self):
        from marketing_voice_zonos3_v1 import fallback_pitch_filters
        for pitch,duration in [(-1.75,1.),(3,1.8),(-3,.65)]:
            f=fallback_pitch_filters(pitch,duration)
            ratio=int(f[0].split("=")[1])/44100
            tempo=1.
            for x in f[2:]:
                v=float(x.split("=")[1]);self.assertGreaterEqual(v,.5);self.assertLessEqual(v,2.)
                tempo*=v
            self.assertAlmostEqual(1/(ratio*tempo),duration,places=6)
    def test_delete_restores_original_pcm_only_at_removed_clip(self):
        from marketing_voice_zonos3_v1 import remove_montage_clip, compose_voice_montage
        base=array("h",[700]*12000).tobytes()
        src=array("h",[1500]*3000).tobytes()
        def clip(i,p):
            return {"id":i,"source_id":i,"cut_start":p,"cut_end":p+3000,
                    "position":p,"length":3000,"source_start":0,"source_end":3000}
        manifest={"base_asset_id":"base","clips":[clip("a",1000),clip("b",6000)]}
        updated,removed=remove_montage_clip(manifest,"a")
        self.assertEqual(removed["id"],"a")
        self.assertEqual([c["id"] for c in updated["clips"]],["b"])
        self.assertEqual(len(manifest["clips"]),2)
        with tempfile.TemporaryDirectory() as d:
            out=compose_voice_montage(base,updated["clips"],lambda _:src,44100,Path(d))
            before=compose_voice_montage(base,manifest["clips"],lambda _:src,44100,Path(d))
        self.assertEqual(out[:12000],base[:12000])
        self.assertEqual(out[12000:],before[12000:])
        self.assertNotEqual(out[12000:18000],base[12000:18000])
        with self.assertRaisesRegex(ValueError,"voice_clip_not_found"):
            remove_montage_clip(updated,"a")
    def test_phrase_phonetics_uses_one_mixed_prompt(self):
        from marketing_voice_zonos3_v1 import phrase_phonetic_plan, ukrainian_lengthened_ipa
        text="  Я подумки кажу: замок.  "
        raw={"подумки":"podˈumkɪ","кажу":"kɑʒˈu"}
        rules,report=phrase_phonetic_plan(text,[],stressify=lambda s:"Я по́думки кажу́: замок.",
            lengthen=lambda w,i:ukrainian_lengthened_ipa(w,i,raw[w]))
        self.assertEqual(spoken_text(text,rules),"  Я \ue000poːdumkɪ\ue001 \ue000kɑʒuː\ue001: замок.  ")
        self.assertEqual(report["dictionary_applied"],2)
        self.assertEqual(report["skipped"][0]["word"],"замок")
        self.assertFalse(report["lexical_stress_guaranteed"])
    def test_phrase_phonetics_respects_confirmed_ipa_and_text(self):
        from marketing_voice_zonos3_v1 import phrase_phonetic_plan
        text="подумки."
        manual=[{"start":0,"end":7,"word":"подумки","pronunciation":{"mode":"ipa","value":"poːdumkɪ"}}]
        rules,report=phrase_phonetic_plan(text,manual,stressify=lambda s:"поду́мки.",
                                         lengthen=lambda *a:self.fail("must not replace confirmed IPA"))
        self.assertEqual(rules,manual)
        self.assertEqual(report["applied"][0]["source"],"confirmed_override")
        with self.assertRaisesRegex(ValueError,"ukrainian_stress_dictionary_text_changed"):
            phrase_phonetic_plan(text,[],stressify=lambda s:"інший текст")
    def test_ipa_uk_preserves_allophones_without_lengthening(self):
        from marketing_voice_zonos3_v1 import ukrainian_allophone_ipa
        first=ukrainian_allophone_ipa("подумки",1,raw_ipa="ˈpɔdʊmkɪ")
        middle=ukrainian_allophone_ipa("подумки",3,raw_ipa="poˈdumkɪ")
        self.assertEqual(first["ipa"],"pɔdʊmkɪ")
        self.assertEqual(middle["ipa"],"podumkɪ")
        self.assertEqual(first["marked_word"],"по́думки")
        with self.assertRaisesRegex(ValueError,"ukrainian_ipa_unsupported"):
            ukrainian_allophone_ipa("подумки",1,raw_ipa="☃")
    def test_contextual_ipa_only_selected_words(self):
        from marketing_voice_zonos3_v1 import contextual_ipa_rules, ukrainian_allophone_ipa
        text="Я подумки уявляю своє майбутнє."
        rules,report=contextual_ipa_rules(text,[{"start":2,"end":9,"vowel":1}],
            phonemize=lambda w,i:ukrainian_allophone_ipa(w,i,raw_ipa="ˈpɔdʊmkɪ"))
        self.assertEqual(spoken_text(text,rules),"Я \ue000pɔdʊmkɪ\ue001 уявляю своє майбутнє.")
        self.assertEqual(rules[0]["ipa_uk_vowel"],1)
        self.assertEqual(len(report),1)
        with self.assertRaisesRegex(ValueError,"contextual_ipa_requires_plain_context"):
            contextual_ipa_rules("подумки",[{"start":0,"end":7,"vowel":1}])
    def test_auto_ipa_uk_no_manual_selection(self):
        from marketing_voice_zonos3_v1 import automatic_ipa_uk_plan, ukrainian_allophone_ipa, Generate
        text="Я подумки кажу: замок."
        raw={"подумки":"ˈpɔdʊmkɪ","кажу":"kɐˈʒu"}
        rules,report=automatic_ipa_uk_plan(text,[],stressify=lambda s:"Я по́думки кажу́: замок.",
            phonemize=lambda w,i:ukrainian_allophone_ipa(w,i,raw_ipa=raw[w]))
        self.assertEqual(spoken_text(text,rules),"Я \ue000pɔdʊmkɪ\ue001 \ue000kɐʒu\ue001: замок.")
        self.assertEqual(report["dictionary_applied"],2)
        self.assertEqual(report["mode"],"uk_dictionary_ipa_uk_allophones_v1")
        self.assertEqual(report["applied"][0]["source"],"dictionary_ipa_uk_allophones")
        self.assertFalse(Generate(revision=1,layer_key="a",text=text).auto_ipa_uk)
    def test_word_cleanup_trims_confirmed_extra_word(self):
        from marketing_voice_zonos3_v1 import word_take_cleanup
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"take.wav"
            sr=44100
            write_wav(path,sr,array("h",[1000]*(2*sr)).tobytes())
            evidence=word_take_cleanup(path,"подумки",{"complete":False},verifier=lambda p:[
                {"word":"подумки","start":0.0,"end":0.72,"probability":.95},
                {"word":"зайве","start":0.91,"end":1.6,"probability":.95}])
            self.assertEqual(evidence["status"],"trimmed")
            self.assertAlmostEqual(len(audio(path)[1])/2/sr,.775,places=3)
    def test_word_cleanup_keeps_uncertain_or_already_short(self):
        from marketing_voice_zonos3_v1 import word_take_cleanup
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"take.wav"
            sr=44100
            raw=array("h",[1000]*sr).tobytes()
            write_wav(path,sr,raw)
            evidence=word_take_cleanup(path,"подумки",{"complete":True},verifier=lambda p:self.fail("short take should not use ASR"))
            self.assertEqual(evidence["status"],"not_checked")
            evidence=word_take_cleanup(path,"подумки",{"complete":False},verifier=lambda p:[
                {"word":"інше","start":0,"end":.5,"probability":.9}])
            self.assertEqual(evidence["status"],"unverified")
            self.assertEqual(audio(path)[1],raw)
    def test_timeline_gain_independent_and_non_destructive(self):
        from marketing_voice_zonos3_v1 import compose_voice_montage, montage_with_gain, remove_montage_clip
        sr=44100
        base=array("h",[1000]*sr).tobytes()
        source=array("h",[2000]*4410).tobytes()
        clip={"id":"clip","source_id":"take","cut_start":4410,"cut_end":8820,
              "position":4410,"length":4410,"source_start":0,"source_end":4410}
        original={"base_asset_id":"base","clips":[clip]}
        edited=montage_with_gain(original,None,-6)
        edited=montage_with_gain(edited,"clip",6)
        with tempfile.TemporaryDirectory() as d:
            rendered=compose_voice_montage(base,edited["clips"],lambda _:source,sr,Path(d),edited["base_gain_db"])
            values=array("h",rendered)
            self.assertEqual(values[1000],501)
            self.assertEqual(values[6600],3991)
            self.assertEqual(len(rendered),len(base))
            self.assertNotIn("gain_db",original["clips"][0])
            self.assertNotIn("base_gain_db",original)
            removed,_=remove_montage_clip(edited,"clip")
            self.assertEqual(removed["base_gain_db"],-6)
            restored=compose_voice_montage(base,removed["clips"],lambda _:source,sr,Path(d),removed["base_gain_db"])
            self.assertEqual(array("h",restored)[6600],501)
            reset=montage_with_gain(removed,None,0)
            self.assertEqual(compose_voice_montage(base,[],lambda _:source,sr,Path(d),reset["base_gain_db"]),base)
    def test_gain_pcm16_limits_and_zero(self):
        from marketing_voice_zonos3_v1 import gain_pcm16
        raw=array("h",[20000,-20000,1000,0]).tobytes()
        self.assertEqual(gain_pcm16(raw,0),raw)
        self.assertEqual(list(array("h",gain_pcm16(raw,12))),[32767,-32768,3981,0])
        with self.assertRaisesRegex(ValueError,"invalid_timeline_gain"):
            gain_pcm16(raw,100)
    def test_independent_clip_fades(self):
        from marketing_voice_zonos3_v1 import compose_voice_montage, clip_fade_lengths
        sr=44100
        base=array("h",[1000]*sr).tobytes()
        source=array("h",[2000]*4410).tobytes()
        clip={"id":"clip","source_id":"take","cut_start":4410,"cut_end":8820,
              "position":4410,"length":4410,"source_start":0,"source_end":4410,
              "fade_in_samples":1000,"fade_out_samples":500}
        with tempfile.TemporaryDirectory() as d:
            rendered=compose_voice_montage(base,[clip],lambda _:source,sr,Path(d))
            values=array("h",rendered)
            self.assertEqual(values[4409],1000)
            self.assertEqual(values[4410],2)
            self.assertEqual(values[5410],2000)
            self.assertEqual(values[8319],2000)
            self.assertEqual(values[8819],4)
            self.assertEqual(values[8820],1000)
            self.assertEqual(len(rendered),len(base))
            self.assertEqual(clip_fade_lengths({**clip,"length":750}),(500,250))
            self.assertEqual(clip_fade_lengths({"length":4410}),(176,176))
    def test_region_partition_preserves_pcm_and_independent_gain(self):
        from marketing_voice_zonos3_v1 import compose_voice_montage, region_partition, montage_with_gain
        sr=44100
        base=array("h",[1000]*sr).tobytes()
        take=array("h",[2000]*4410).tobytes()
        word={"id":"word","source_id":"take","cut_start":4410,"cut_end":8820,
              "position":4410,"length":4410,"source_start":0,"source_end":4410,
              "word_start":0,"word_end":4}
        manifest={"base_asset_id":"base","clips":[word]}
        sources={"take":take}
        with tempfile.TemporaryDirectory() as d:
            temp=Path(d)
            def render(m):
                return compose_voice_montage(base,m["clips"],sources.__getitem__,sr,temp)
            original=render(manifest)
            sources["snapshot"]=original
            m,ids=region_partition(manifest,"snapshot",sr,3000,12000)
            self.assertEqual(render(m),original)
            changed=montage_with_gain(m,ids[0],-6)
            rendered=render(changed)
            self.assertEqual(rendered[:6000],original[:6000])
            self.assertEqual(rendered[24000:],original[24000:])
            self.assertNotEqual(rendered[6000:24000],original[6000:24000])
            sources["edited"]=rendered
            split,pieces=region_partition(changed,"edited",sr,3000,12000,7500)
            self.assertEqual(len(pieces),2)
            self.assertEqual(render(split),rendered)
            sources["split"]=rendered
            merged,ids=region_partition(split,"split",sr,3000,12000)
            self.assertEqual(render(merged),rendered)
            self.assertEqual(len([c for c in merged["clips"] if c.get("kind")=="region"]),1)
            muted,ids=region_partition(merged,"split",sr,3000,12000,mute=True)
            out=render(muted)
            self.assertEqual(out[6000:24000],bytes(18000))
            self.assertEqual(out[:6000],rendered[:6000])
            self.assertEqual(out[24000:],rendered[24000:])
    def test_cut_existing_word_never_restores_base(self):
        from marketing_voice_zonos3_v1 import compose_voice_montage, region_partition
        sr=44100
        base=array("h",[1000]*sr).tobytes()
        take=array("h",[2000]*4410).tobytes()
        word={"id":"word","source_id":"take","cut_start":4410,"cut_end":8820,
              "position":4410,"length":4410,"source_start":0,"source_end":4410}
        manifest={"base_asset_id":"base","clips":[word]}
        with tempfile.TemporaryDirectory() as d:
            temp=Path(d)
            sources={"take":take}
            before=compose_voice_montage(base,[word],sources.__getitem__,sr,temp)
            sources["snapshot"]=before
            cut,_=region_partition(manifest,"snapshot",sr,4410,8820,mute=True)
            result=compose_voice_montage(base,cut["clips"],sources.__getitem__,sr,temp)
            self.assertEqual(result[8820:17640],bytes(8820))
            self.assertEqual(result[:8820],before[:8820])
            self.assertEqual(result[17640:],before[17640:])
if __name__=="__main__":
    unittest.main()


class TimelineMatchingTests(unittest.TestCase):
    def test_skip_extra_words_keep_real_gaps_and_digit(self):
        from marketing_voice_zonos3_v1 import match_timeline_tokens
        observed=[dict(word=w,start=a,end=b,probability=.9) for w,a,b in [
            ("ну",0,.1),("П'ять",.4,.7),("слів",1.3,1.6),("далі",2.5,2.9)]]
        self.assertEqual(match_timeline_tokens(["5 слів — далі"],observed,(0,3)),
                         [[[.4,.7],[1.3,1.6],[1.3,1.6],[2.5,2.9]]])
    def test_missing_word_not_assigned_neighbor_timestamp(self):
        from marketing_voice_zonos3_v1 import match_timeline_tokens
        observed=[dict(word="слово",start=.1,end=.4,probability=.95),
                  dict(word="далі",start=1.5,end=1.9,probability=.95)]
        self.assertEqual(match_timeline_tokens(["слово пропуск далі"],observed,(0,2)),
                         [[[.1,.4],None,[1.5,1.9]]])
    def test_real_span_and_monotonic_repetition(self):
        from marketing_voice_zonos3_v1 import match_timeline_tokens
        observed=[dict(word="так",start=a,end=b,probability=.99) for a,b in
                  [(0,.2),(1,1.3),(2,2.4)]]
        self.assertEqual(match_timeline_tokens(["так так"],observed,(.5,3)),
                         [[[1,1.3],[2,2.4]]])


class TimelineRecoveryTests(unittest.TestCase):
    def test_recovers_missing_short_words_from_anchored_retry(self):
        from marketing_voice_zonos3_v1 import merge_timeline_recovery
        tokens=["Яке","запитання","ви","подумки"]
        old=[None,[.4,1.1],None,[1.4,2]]
        new=[[.1,.35],[.4,1.1],[1.12,1.35],[1.4,2]]
        self.assertEqual(merge_timeline_recovery(tokens,old,new),new)

    def test_rejects_retry_that_relocates_known_word(self):
        from marketing_voice_zonos3_v1 import merge_timeline_recovery
        old=[None,[.5,1]]
        self.assertEqual(merge_timeline_recovery(["яке","слово"],old,[[.1,.2],[1.5,2]]),old)

    def test_recovers_swallowed_word_only_with_consistent_full_retry(self):
        from marketing_voice_zonos3_v1 import merge_timeline_recovery
        old=[None,[0,1.1],[1.2,2]]
        new=[[0,.25],[.25,1.1],[1.2,2]]
        self.assertEqual(merge_timeline_recovery(["яке","слово","далі"],old,new),new)

    def test_no_prompt_only_recovery_when_no_anchors(self):
        from marketing_voice_zonos3_v1 import merge_timeline_recovery
        self.assertEqual(merge_timeline_recovery(["яке"],[None],[[.1,.2]]),[None])

    def test_windows_include_actual_adjacent_words(self):
        from marketing_voice_zonos3_v1 import timeline_recovery_windows
        windows=timeline_recovery_windows(["Яке","запитання","ви","подумки"],
                                          [None,[.4,1.1],None,[1.4,2]],(0,2.2))
        self.assertEqual(windows[0],(0,2,(0,1.3)))
        self.assertEqual(windows[1],(1,4,(.2,2.2)))


class TimelineManualTests(unittest.TestCase):
    def test_manual_overrides_and_clips_swallowed_word(self):
        from marketing_voice_zonos3_v1 import apply_timeline_manual
        self.assertEqual(apply_timeline_manual(["яке","питання","ви","далі"],
            [[0,.3],[.3,1.3],None,[1.5,2]],
            [None,None,[1.1,1.4],None],(0,2)),
            [[0,.3],[.3,1.1],[1.1,1.4],[1.5,2]])

    def test_manual_order_rejected(self):
        from marketing_voice_zonos3_v1 import apply_timeline_manual
        with self.assertRaisesRegex(ValueError,"invalid_manual_word_bounds"):
            apply_timeline_manual(["ви","тут"],[None,None],[[1,2],[.5,1.1]],(0,3))

    def test_manual_survives_repeat_alignment(self):
        from marketing_voice_zonos3_v1 import apply_timeline_manual
        self.assertEqual(apply_timeline_manual(["ви","тут"],[[.2,.6],[.6,1]],
            [[.1,.4],None],(0,2)),[[.1,.4],[.6,1]])


class CleanWordTakeTests(unittest.TestCase):
    def test_context_selects_correct_occurrence(self):
        from marketing_voice_zonos3_v1 import context_word_prompt
        text="ви бачите ви зараз"
        prompt,expected,index=context_word_prompt(text,10,12,"ви","ви")
        self.assertEqual((prompt,expected,index),("бачите ви зараз.","бачите ви зараз",1))

    def test_unfinished_context_is_rejected(self):
        from marketing_voice_zonos3_v1 import verified_context_take
        with self.assertRaisesRegex(ValueError,"word_generation_no_eos"):
            verified_context_take(None,None,"слово",0,{"complete":False})

    def test_original_bounds_without_estimation(self):
        from marketing_voice_zonos3_v1 import original_take_bounds
        with tempfile.TemporaryDirectory() as d:
            old={"asset_id":"a","text":"одне слово","duration":3}
            self.assertEqual(original_take_bounds(Path(d),old,0,4,(.2,.7))["a"],8820)
            with self.assertRaisesRegex(ValueError,"word_original_bounds_required"):
                original_take_bounds(Path(d),old,0,4)
            old["montage"]={"clips":[{"word_start":0,"word_end":4,"position":44100,"length":22050}]}
            self.assertEqual(original_take_bounds(Path(d),old,0,4,(.2,.7))["a"],44100)


class ContextAuditionTests(unittest.TestCase):
    def test_target_with_one_misrecognized_neighbor(self):
        from marketing_voice_zonos3_v1 import context_target_interval
        observed=[{"word":"інше","start":0,"end":.3,"probability":.9},
                  {"word":"відсутність","start":.3,"end":.9,"probability":.85},
                  {"word":"відповіді","start":.9,"end":1.4,"probability":.9}]
        hit=context_target_interval("А відсутність відповіді",1,observed,44100,88200)
        self.assertEqual(hit["match"],"anchored_target")
        self.assertEqual((hit["a"],hit["b"]),(13230,39690))

    def test_ambiguous_repeat_is_not_isolated(self):
        from marketing_voice_zonos3_v1 import context_target_interval
        observed=[{"word":"ви","start":0,"end":.3,"probability":.9},
                  {"word":"ви","start":.5,"end":.8,"probability":.9}]
        with self.assertRaisesRegex(ValueError,"word_context_verification_failed"):
            context_target_interval("слово ви знаєте",1,observed,44100,44100)

    def test_unverified_wav_is_kept_for_audition(self):
        from marketing_voice_zonos3_v1 import audition_context_take
        with tempfile.TemporaryDirectory() as d:
            raw=Path(d)/"context.wav"
            out=Path(d)/"take.wav"
            write_wav(raw,44100,array("h",[100]*22050).tobytes())
            evidence=audition_context_take(raw,out,"слово",0,{"complete":False})
            self.assertEqual(evidence["status"],"context_preview")
            self.assertFalse(evidence["insertable"])
            self.assertEqual(out.read_bytes(),raw.read_bytes())


class IsolatedWordModesTests(unittest.TestCase):
    def test_only_one_word_for_every_neural_prompt(self):
        from marketing_voice_zonos3_v1 import isolated_word_prompt
        for spoken in ("відсутність","відсу́тність","\ue000ʋidʒsutnʲisʲtʲ\ue001","директ"):
            self.assertEqual(isolated_word_prompt(spoken,"відсутність"),spoken)
        for spoken in ("А відсутність відповіді","\ue000a b\ue001","два слова"):
            with self.assertRaisesRegex(ValueError,"word_pronunciation_requires_single_word"):
                isolated_word_prompt(spoken,"відсутність")

    def test_unverified_word_remains_auditionable_but_needs_confirmation(self):
        from marketing_voice_zonos3_v1 import isolated_word_review,require_word_review
        report=isolated_word_review(None,"слово",{"complete":False},
             cleanup=lambda *args:{"status":"unverified"})
        self.assertTrue(report["requires_confirmation"])
        meta={"engine":{"word_cleanup":report}}
        with self.assertRaisesRegex(ValueError,"word_listen_confirmation_required"):
            require_word_review(meta,False)
        require_word_review(meta,True)

    def test_verified_eos_take_needs_no_extra_confirmation(self):
        from marketing_voice_zonos3_v1 import isolated_word_review
        report=isolated_word_review(None,"слово",{"complete":True},
             cleanup=lambda *args:{"status":"trimmed"})
        self.assertFalse(report["requires_confirmation"])


class AcousticStressRepairTests(unittest.TestCase):
    def test_shared_boundary_frame_is_separated(self):
        from marketing_voice_zonos3_v1 import separate_touching_vowels
        self.assertEqual(separate_touching_vowels({1:(0,4410),4:(3969,8820)},44100),
                         {1:(0,4189),4:(4189,8820)})
        with self.assertRaisesRegex(ValueError,"vowel_alignment_uncertain"):
            separate_touching_vowels({1:(0,6000),4:(3000,8820)},44100)

    def test_original_target_can_survive_unrelated_asr_error(self):
        from marketing_voice_zonos3_v1 import locate_original_word_for_edit
        with tempfile.TemporaryDirectory() as d:
            wav=Path(d)/"original.wav"
            write_wav(wav,44100,array("h",[100]*88200).tobytes())
            observed=[{"word":"інше","start":0,"end":.3,"probability":.9},
                      {"word":"відсутність","start":.3,"end":.9,"probability":.9},
                      {"word":"відповіді","start":.9,"end":1.4,"probability":.9}]
            self.assertEqual(locate_original_word_for_edit(wav,"А відсутність відповіді",2,13,
                             recognizer=lambda _:observed),(.3,.9))


class StressInEditedAudioTests(unittest.TestCase):
    def test_gain_region_does_not_block_original_word(self):
        from marketing_voice_zonos3_v1 import original_take_bounds
        with tempfile.TemporaryDirectory() as d:
            region={"id":"r","kind":"region","position":0,"length":44100,"gain_db":3}
            old={"asset_id":"a","text":"одне слово","duration":2,"montage":{"clips":[region]}}
            self.assertEqual(original_take_bounds(Path(d),old,0,4,(.2,.6))["a"],8820)
            region["muted"]=True
            with self.assertRaisesRegex(ValueError,"word_original_bounds_overlap"):
                original_take_bounds(Path(d),old,0,4,(.2,.6))

    def test_region_replacement_preserves_every_sample_outside_word(self):
        from marketing_voice_zonos3_v1 import fixed_word_region_replacement,compose_voice_montage
        sr=44100
        total=sr
        a,b=8820,17640
        raw=array("h",[1000]*total).tobytes()
        region={"id":"r","kind":"region","source_id":"base","word_start":-1,"word_end":-1,
                "position":2000,"length":20000,"cut_start":2000,"cut_end":22000,
                "source_start":2000,"source_end":22000,"gain_db":3,
                "fade_in_samples":1000,"fade_out_samples":1000}
        with tempfile.TemporaryDirectory() as d:
            temp=Path(d)
            old=compose_voice_montage(raw,[region],lambda _:raw,sr,temp)
            clips=fixed_word_region_replacement({"clips":[region]},"snapshot",total,a,b,b-a)
            clips.append({"id":"w","source_id":"take","word_start":0,"word_end":4,
                          "position":a,"length":b-a,"cut_start":a,"cut_end":b,
                          "source_start":0,"source_end":b-a,"fade_in_samples":0,"fade_out_samples":0})
            take=array("h",[1800]*(b-a)).tobytes()
            assets={"base":raw,"snapshot":old,"take":take}
            new=compose_voice_montage(raw,clips,lambda k:assets[k],sr,temp)
            self.assertEqual(new[:a*2],old[:a*2])
            self.assertEqual(new[b*2:],old[b*2:])
            self.assertEqual(new[a*2:b*2],take)
            with self.assertRaisesRegex(ValueError,"word_region_requires_fixed_duration"):
                fixed_word_region_replacement({"clips":[region]},"snapshot",total,a,b,b-a+1)


class WordOverwriteTests(unittest.TestCase):
    def test_overwrite_across_word_and_region_preserves_outside_pcm(self):
        from marketing_voice_zonos3_v1 import overwrite_word_interval,compose_voice_montage
        sr=44100
        total=sr
        raw=array("h",[1000]*total).tobytes()
        def clip(id,p,n,source,kind="word",cut=None,word_start=0,word_end=4):
            a=p if cut is None else cut
            return {"id":id,"kind":kind,"source_id":source,"word":"слово",
                    "word_start":word_start,"word_end":word_end,"position":p,"length":n,
                    "cut_start":a,"cut_end":a+n,"source_start":0,"source_end":n,
                    "gain_db":0,"fade_in_samples":0,"fade_out_samples":0}
        moved=clip("moved",10000,5000,"moved",cut=2000)
        region=clip("region",12000,5000,"region",kind="region",word_start=-1,word_end=-1)
        region["gain_db"]=3
        region["fade_in_samples"]=500
        unrelated=clip("unrelated",30000,5000,"unrelated",word_start=10,word_end=15)
        assets={"base":raw,"moved":array("h",[2000]*5000).tobytes(),
                "region":array("h",[3000]*5000).tobytes(),
                "unrelated":array("h",[4000]*5000).tobytes()}
        with tempfile.TemporaryDirectory() as d:
            old=compose_voice_montage(raw,[moved,region,unrelated],assets.__getitem__,sr,Path(d))
            assets["snapshot"]=old
            a,b=11000,15000
            assets["take"]=array("h",[5000]*(b-a)).tobytes()
            keep=overwrite_word_interval({"clips":[moved,region,unrelated]},"snapshot",total,a,b,5,9)
            self.assertIn(unrelated,keep)
            self.assertTrue(all(c["position"]+c["length"]<=a or c["position"]>=b for c in keep))
            new=compose_voice_montage(raw,keep+[clip("take",a,b-a,"take",word_start=5,word_end=9)],assets.__getitem__,sr,Path(d))
            self.assertEqual(new[:a*2],old[:a*2])
            self.assertEqual(new[b*2:],old[b*2:])
            self.assertEqual(new[a*2:b*2],assets["take"])
            self.assertEqual(len(new),len(old))

    def test_overwrite_does_not_shift_at_end(self):
        from marketing_voice_zonos3_v1 import overwrite_word_interval
        with self.assertRaisesRegex(ValueError,"word_clip_outside_timeline"):
            overwrite_word_interval({"clips":[]},"snapshot",44100,43000,46000,0,4)


class ClipOverwriteMoveTests(unittest.TestCase):
    def test_move_region_into_adjacent_region_and_leave_silence(self):
        from marketing_voice_zonos3_v1 import overwrite_clip_edit,compose_voice_montage
        sr=44100
        total=sr
        raw=array("h",[1000]*total).tobytes()
        def region(id,p,n,gain):
            return {"id":id,"kind":"region","word":"Ділянка","word_start":-1,"word_end":-1,
                    "source_id":"base","position":p,"length":n,"cut_start":p,"cut_end":p+n,
                    "source_start":p,"source_end":p+n,"source_count":total,
                    "cut_follows_clip":True,"gain_db":gain,"fade_in_samples":0,"fade_out_samples":0}
        one=region("one",4000,8000,3)
        two=region("two",12000,10000,-3)
        untouched=region("untouched",30000,5000,2)
        clips=[one,two,untouched]
        with tempfile.TemporaryDirectory() as d:
            assets={"base":raw}
            old=compose_voice_montage(raw,clips,assets.__getitem__,sr,Path(d))
            assets["snapshot"]=old
            new=overwrite_clip_edit({"clips":clips},"snapshot",total,one,{**one,"position":15000})
            self.assertIn(untouched,new)
            moved=next(c for c in new if c["id"]=="one")
            self.assertEqual((moved["position"],moved["cut_start"],moved["gain_db"]),(15000,15000,3))
            pcm=compose_voice_montage(raw,new,assets.__getitem__,sr,Path(d))
            self.assertEqual(pcm[8000:24000],bytes(16000))
            self.assertEqual(pcm[30000:46000],old[8000:24000])
            self.assertEqual(pcm[:8000],old[:8000])
            self.assertEqual(pcm[24000:30000],old[24000:30000])
            self.assertEqual(pcm[46000:],old[46000:])
            self.assertEqual(len(pcm),len(old))


class ClipLeftMoveTrimTests(unittest.TestCase):
    def test_move_left_to_zero_and_trim_left(self):
        from marketing_voice_zonos3_v1 import overwrite_clip_edit,compose_voice_montage
        sr=44100
        raw=array("h",range(20000)).tobytes()
        clip={"id":"word","kind":"region","word":"Ділянка","word_start":-1,"word_end":-1,
              "source_id":"base","position":6000,"length":8000,"cut_start":6000,"cut_end":14000,
              "source_start":6000,"source_end":14000,"source_count":20000,
              "cut_follows_clip":True,"gain_db":0,"fade_in_samples":0,"fade_out_samples":0}
        assets={"base":raw,"snapshot":raw}
        with tempfile.TemporaryDirectory() as d:
            new=overwrite_clip_edit({"clips":[clip]},"snapshot",20000,clip,{**clip,"position":0})
            moved=next(c for c in new if c["id"]=="word")
            pcm=compose_voice_montage(raw,new,assets.__getitem__,sr,Path(d))
            self.assertEqual(pcm[:16000],raw[12000:28000])
            self.assertEqual(pcm[16000:28000],bytes(12000))
            self.assertEqual(pcm[28000:],raw[28000:])
            assets["snapshot2"]=pcm
            trimmed=overwrite_clip_edit({"clips":new},"snapshot2",20000,moved,
                  {**moved,"position":2000,"length":6000,"source_start":8000})
            output=compose_voice_montage(raw,trimmed,assets.__getitem__,sr,Path(d))
            self.assertEqual(output[:4000],bytes(4000))
            self.assertEqual(output[4000:16000],pcm[4000:16000])
            self.assertEqual(output[16000:],pcm[16000:])


class AutoWordTailTests(unittest.TestCase):
    def test_full_take_extends_tail_without_moving_anchor(self):
        from marketing_voice_zonos3_v1 import auto_word_clip_interval, montage_base_pcm, overwrite_word_interval, compose_voice_montage
        sr=44100
        total=sr
        start=sr-3000
        count=round(.965*sr)
        a,b,new_total=auto_word_clip_interval(start,count,total)
        self.assertEqual((a,b,new_total),(start,start+count,start+count))
        base=array("h",[100]*total).tobytes()
        take=array("h",[500]*count).tobytes()
        manifest={"clips":[],"timeline_samples":new_total}
        clips=overwrite_word_interval(manifest,"old",new_total,a,b,0,1)
        clips.append({"id":"new","source_id":"take","word":"5","word_start":0,"word_end":1,
                      "position":a,"length":count,"cut_start":a,"cut_end":b,
                      "source_start":0,"source_end":count,"source_count":count,"cut_follows_clip":True,
                      "fade_in_samples":0,"fade_out_samples":0})
        with tempfile.TemporaryDirectory() as d:
            rendered=compose_voice_montage(montage_base_pcm(base,manifest),clips,lambda _:take,sr,Path(d))
        self.assertEqual(len(rendered),2*new_total)
        self.assertEqual(rendered[:2*a],base[:2*a])
        self.assertEqual(rendered[2*a:],take)

    def test_ordinary_insert_retains_duration(self):
        from marketing_voice_zonos3_v1 import auto_word_clip_interval, montage_base_pcm
        self.assertEqual(auto_word_clip_interval(10000,5000,44100),(10000,15000,44100))
        self.assertEqual(montage_base_pcm(bytes(88200),{}),bytes(88200))

    def test_repeated_insert_keeps_extended_axis(self):
        from marketing_voice_zonos3_v1 import auto_word_clip_interval, montage_base_pcm
        base=bytes(88200)
        extended=montage_base_pcm(base,{"timeline_samples":60000})
        self.assertEqual(len(extended)//2,60000)
        self.assertEqual(auto_word_clip_interval(50000,15000,len(extended)//2),(50000,65000,65000))

    def test_project_limit_and_invalid_lengths(self):
        from marketing_voice_zonos3_v1 import auto_word_clip_interval, montage_base_pcm
        with self.assertRaisesRegex(ValueError,"word_clip_project_limit"):
            auto_word_clip_interval(2645000,5000,2646000)
        with self.assertRaisesRegex(ValueError,"word_clip_outside_timeline"):
            auto_word_clip_interval(100,100,44100)
        with self.assertRaisesRegex(ValueError,"invalid_montage_length"):
            montage_base_pcm(bytes(88200),{"timeline_samples":100})


class PhraseCompletionTests(unittest.TestCase):
    def test_recognized_prefix_with_missing_tail(self):
        from marketing_voice_zonos3_v1 import phrase_coverage
        text = "Скільки ваших запитань залишилося без відповіді"
        observed = [{"word": w, "start": i*.5, "end": i*.5+.4, "probability": .95}
                    for i,w in enumerate(text.split()[:4])]
        result = phrase_coverage(text, observed, 3)
        self.assertEqual(result["status"], "likely_incomplete")
        self.assertEqual(result["tail"], ["без", "відповіді"])
        self.assertEqual(result["matched"], 4)

    def test_complete_phrase_and_uncertain_asr(self):
        from marketing_voice_zonos3_v1 import phrase_coverage
        text = "У вас є питання?"
        observed = [{"word": w, "start": i*.5, "end": i*.5+.4, "probability": .95}
                    for i,w in enumerate(text.split())]
        self.assertEqual(phrase_coverage(text, observed, 3)["status"], "matched")
        self.assertEqual(phrase_coverage(text, [], 3)["status"], "unverified")

    def test_retry_uses_next_seed(self):
        from unittest.mock import patch
        from marketing_voice_zonos3_v1 import synth_complete_phrase, Settings
        with patch("marketing_voice_zonos3_v1.synth", side_effect=[{}, {}]) as generate, patch(
            "marketing_voice_zonos3_v1.verify_phrase_audio",
            side_effect=[{"status":"likely_incomplete"}, {"status":"matched"}]):
            result = synth_complete_phrase("Текст", "Текст", Settings(seed=42), "out.wav")
            self.assertEqual([c.args[1].seed for c in generate.call_args_list], [42,43])
            self.assertEqual(result["phrase_coverage"]["status"], "matched")

    def test_two_incomplete_takes_rejected(self):
        from unittest.mock import patch
        from marketing_voice_zonos3_v1 import synth_complete_phrase, Settings
        with patch("marketing_voice_zonos3_v1.synth", return_value={}), patch(
            "marketing_voice_zonos3_v1.verify_phrase_audio", return_value={"status":"likely_incomplete"}):
            with self.assertRaisesRegex(ValueError, "phrase_generation_missing_tail"):
                synth_complete_phrase("Текст", "Текст", Settings(), "out.wav")

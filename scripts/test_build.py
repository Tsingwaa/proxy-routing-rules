import ipaddress
import json
import unittest
import build


class RuleFormats(unittest.TestCase):
    def test_client_semantics(self):
        outputs = build.rendered()
        _, groups, domains = build.read_domains()
        # Converting between clients must preserve exact versus suffix matching.
        yaml_values = [json.loads(x.strip()[2:]) for x in outputs['rules/stash/common.yaml'].splitlines() if x.startswith('  - ')]
        converted = [('DOMAIN-SUFFIX,' + v[2:]) if v.startswith('+.') else ('DOMAIN,' + v) for v in yaml_values]
        self.assertEqual(converted, domains)
        for client in ('shadowrocket', 'surge'):
            text_rules = [x for x in outputs[f'rules/{client}/common.list'].splitlines() if x.startswith('DOMAIN')]
            self.assertEqual(text_rules, domains)
            self.assertEqual(sum(len(rs) for rs in groups.values()), len(text_rules))
        stash_ips = [ipaddress.ip_network(json.loads(x.strip()[2:])) for x in outputs['rules/stash/optional-ip.yaml'].splitlines() if x.startswith('  - ')]
        self.assertEqual(stash_ips, build.read_ips()[1])
        # Surge requires IP-CIDR6 for IPv6; Shadowrocket uses IP-CIDR for both.
        for client in ('shadowrocket', 'surge'):
            networks = []
            for x in outputs[f'rules/{client}/optional-ip.list'].splitlines():
                if x.startswith('IP-CIDR'):
                    kind, cidr, flag = x.split(',')
                    network = ipaddress.ip_network(cidr)
                    expected = 'IP-CIDR6' if client == 'surge' and network.version == 6 else 'IP-CIDR'
                    self.assertEqual(kind, expected)
                    self.assertEqual(flag, 'no-resolve')
                    networks.append(network)
            self.assertEqual(networks, build.read_ips()[1])

    def test_clean_egress_scope(self):
        text = build.rendered()['rules/shadowrocket/clean-egress.list']
        rules = [line.split(',') for line in text.splitlines() if line.startswith('DOMAIN')]
        common = set(build.read_domains()[2])
        for rule in rules:
            if rule[1] in 'facebook.com facebook.net fb.com fbcdn.com fbcdn.net fbsbx.com fbsbx.net whatsapp.com whatsapp.net whatsapp.biz wa.me'.split():
                self.assertIn(','.join(rule), common)
        def matches(host):
            return any(host == d or k == 'DOMAIN-SUFFIX' and host.endswith('.' + d) for k, d in rules)

        for host in 'chatgpt.com codex-cloud-environments.chatgpt.com auth.openai.com cdn.oaistatic.com files.oaiusercontent.com api.anthropic.com claude.ai platform.claude.com bridge.claudeusercontent.com gemini.google.com aistudio.google.com generativelanguage.googleapis.com accounts.google.com graph.facebook.com connect.facebook.net fb.com fbcdn.com scontent.xx.fbcdn.net fbsbx.com fbsbx.net web.whatsapp.com media.whatsapp.net whatsapp.biz wa.me'.split():
            self.assertTrue(matches(host), host)
        for host in 'youtube.com googlevideo.com github.com registry.npmjs.org static.microsoft.com docker.com tiktok.com instagram.com messenger.com notfacebook.com whatsapp.net.example.org notwa.me hsbc.com.hk tenant.amazonaws.com notchatgpt.com chatgpt.com.example.org'.split():
            self.assertFalse(matches(host), host)
        for host in (
            'muse.ai', 'applink.muse.ai', 'platform.muse.ai', 'auth.meta.com',
            'eu.od.auth.meta.com', 'accountscenter.meta.com', 'agent.meta.ai',
            'ecto1.meta.ai', 'hatch.meta.ai', 'hatch-api.meta.ai',
            'gateway.meta.ai', 'edge-chat.meta.ai', 'edge-chat-latest.meta.ai',
            'shortwave.meta.ai', 'hatch.metaaivm.com', 'cf.ecto1usercontent.com',
            's.metaaiusercontent.com', 'test.meta-agents-apps.workers.dev',
        ):
            self.assertTrue(matches(host), host)
        for host in ('notmuse.ai', 'muse.ai.example.org', 'www.meta.com', 'meta.ai', 'other.workers.dev'):
            self.assertFalse(matches(host), host)

    def test_google_ai_clean_egress(self):
        _, _, rules = build.read_domains('clean-egress.list')
        entries = [rule.split(',') for rule in rules]

        def matches(host):
            return any(host == d or k == 'DOMAIN-SUFFIX' and host.endswith('.' + d)
                       for k, d in entries)

        for host in (
            'gemini.google.com', 'gemini.google', 'geminiweb-pa.clients6.google.com',
            'appsgenaiserver-pa.googleapis.com', 'accounts.google.com',
            'myaccount.google.com', 'oauth2.googleapis.com',
            'openidconnect.googleapis.com', 'apis.google.com', 'www.googleapis.com',
            'ssl.gstatic.com', 'lh3.googleusercontent.com', 'fonts.gstatic.com',
            'aistudio.google.com', 'ai.google.dev', 'generativelanguage.googleapis.com',
            'notebook.google.com', 'notebooklm.google.com', 'notebook.google',
            'notebooklm-pa.googleapis.com', 'labs.google', 'flow.google.com',
            'aisandbox-pa.googleapis.com', 'stitch.google.com', 'jules.google',
            'opal.google', 'antigravity.google', 'antigravity-pa.googleapis.com',
            'cloudaicompanion.googleapis.com', 'cloudcode-pa.googleapis.com',
            'businessaicode.eu.rep.googleapis.com', 'aiplatform.googleapis.com',
            'asia-southeast1-aiplatform.googleapis.com', 'sts.googleapis.com',
        ):
            with self.subTest(host=host):
                self.assertTrue(matches(host))
        for host in (
            'gemini.com', 'www.gemini.com', 'gemini.google.com.example.org',
            'google.com.example.org', 'notgoogle.com', 'youtube.com', 'm.youtube.com',
            'r1.googlevideo.com', 'notgoogle-analytics.com',
            'googleapis.com.example.org', 'gstatic.com.example.org', 'notgoogleusercontent.com',
        ):
            with self.subTest(host=host):
                self.assertFalse(matches(host))

    def test_google_effective_routing(self):
        def entries(name):
            return [line.split(',') for line in build.read_domains(name)[2]]

        clean, common = entries('clean-egress.list'), entries('common.list')

        def matches(host, rules):
            return any(host == domain or kind == 'DOMAIN-SUFFIX' and host.endswith('.' + domain)
                       for kind, domain in rules)

        def route(host):
            if matches(host, clean):
                return 'AI'
            if matches(host, common):
                return 'Proxy'
            return None

        expected = {
            'AI': (
                'gemini.google.com', 'gemini.google', 'geminiweb-pa.clients6.google.com',
                'accounts.google.com', 'accounts.google.com.sg', 'accounts.google.com.hk',
                'oauth2.googleapis.com', 'apis.google.com', 'www.googleapis.com',
                'ssl.gstatic.com', 'www.gstatic.com', 'fonts.googleapis.com', 'fonts.gstatic.com',
                'lh3.googleusercontent.com', 'aistudio.google.com', 'generativelanguage.googleapis.com',
                'alkalimakersuiteapplets.pa.clients6.google.com', 'preview.scf.usercontent.goog',
                'aistudiocdn.com', 'notebooklm.google.com', 'jules.google', 'antigravity.google',
                'businessaicode.eu.rep.googleapis.com', 'asia-southeast1-aiplatform.googleapis.com',
            ),
            'Proxy': (
                'www.google.com', 'www.google.com.sg', 'www.google.cn', 'www.google.com.cn',
                'www.google.com.br', 'www.google.co.uk', 'mail.google.com', 'gmail.com',
                'docs.google.com', 'drive.google.com', 'drive.googleapis.com',
                'maps.googleapis.com', 'maps.gstatic.com', 'photos.google.com', 'storage.googleapis.com',
                'play.google.com', 'play.googleapis.com', 'play-fe.googleapis.com',
                'android.clients.google.com', 'android.apis.google.com', 'android.com',
                'dl.google.com', 'dl-ssl.google.com', 'play-lh.googleusercontent.com',
                'play-apps-features.googleusercontent.com', 'services.googleapis.cn',
                'rr1.xn--ngstr-lra8j.com', 'rr1.xn--ngstr-cn-8za9o.com',
                'redirector.gvt1.com', 'r1.gvt2.com', 'r1.gvt3.com',
                'www.youtube.com', 'www.youtube-nocookie.com', 'i.ytimg.com', 'r1.googlevideo.com',
                'www.google-analytics.com', 'region1.google-analytics.com',
            ),
            None: (
                'gemini.com', 'notgoogle.com', 'notgoogle-analytics.com', 'notgoogleapis.com',
                'google.com.sg.example.org', 'googleapis.cn.example.org', 'gvt1.com.example.org',
                'preview.scf.usercontent.goog.example.org', 'aistudiocdn.com.example.org',
            ),
        }
        for policy, hosts in expected.items():
            for host in hosts:
                with self.subTest(host=host):
                    self.assertEqual(route(host), policy)

    def test_required_services(self):
        rules = build.read_domains()[2]
        def matches(host):
            return any(host == d or k == 'DOMAIN-SUFFIX' and host.endswith('.' + d) for k, d in (r.split(',') for r in rules))
        hosts = 'v2ex.com i.v2ex.co reddit.com redd.it x.com twimg.com telegram.org t.me instagram.com cdninstagram.com facebook.com fbcdn.net threads.com whatsapp.net messenger.com tiktok.com tiktokcdn.com discord.com discordapp.net slack.com slack-files.com line.me line-scdn.net snapchat.com pinterest.com linkedin.com github.com githubusercontent.com google.com maps.googleapis.com youtube.com googlevideo.com lazada.sg lazcdn.com ibkr.com ibllc.com bochk.com hsbc.com.hk wise.com notion.so notionusercontent.com gemini.google.com chatgpt.com oaistatic.com claude.ai claudemcpcontent.com grok.com grokusercontent.com muse.ai metaaivm.com cursor.sh cursorvm.com guzzoni.apple.com apple-relay.apple.com'.split()
        for host in hosts:
            self.assertTrue(matches(host), host)
        for host in ['notgithub.com', 'google.com.evil.example', 'evilwise.com', 'unknown.example']:
            self.assertFalse(matches(host), host)


if __name__ == '__main__':
    unittest.main()

"""No SSH, site requests, config files, Nginx or database are accessed."""

import pytest

from scripts.staging_deploy_v3.nginx_config import (
    expand_includes,
    parse,
    server_projection,
)


def test_follow_only_master_include_chain_and_preserve_http_context():
    seen = []

    def include(current, pattern):
        seen.append((current, pattern))
        assert (current, pattern) == ("/main.conf", "enabled/*.conf")
        return [
            ("/active.conf", "server {listen 443 ssl; server_name photo.example.com;}")
        ]

    tree = expand_includes(
        parse("http {include enabled/*.conf;} stream {server {listen 3306;}}"),
        "/main.conf",
        include,
    )
    assert len(server_projection(tree)) == 1
    assert server_projection(tree)[0]["serverNames"] == ["photo.example.com"]
    assert seen == [("/main.conf", "enabled/*.conf")]


def test_never_export_credentials_private_keys_or_proxy_parameters():
    text = """http {server {listen 443 ssl default_server;
       server_name photo.example.com ~regex.example.com *.example.com _;
       ssl_certificate /public/fullchain.pem;
       ssl_certificate_key /private/key.pem;
       ssl_password_file /private/password;
       location / {proxy_pass http://user:secret@backend;}
    }}"""
    row = server_projection(parse(text))[0]
    assert row["publicCertificatePaths"] == ["/public/fullchain.pem"]
    assert row["unusableNameCount"] == 3
    assert row["verifiedLoadedConfig"] is False
    assert not any(value in str(row) for value in ["secret", "/private", "backend"])


def test_quotes_comments_and_escaped_spaces_do_not_create_fake_blocks():
    text = """# server {server_name wrong.example.com;}
    http {server {listen 80; server_name "real.example.com";
      set $test "# not a comment; } server {";
      set $other escaped\\ space;
    }}"""
    assert server_projection(parse(text))[0]["serverNames"] == ["real.example.com"]


def test_empty_and_quoted_syntax_characters_stay_literal_arguments():
    tree = parse(
        'http {server {set $empty ""; set $brace "}"; set $semi ";"; server_name photo.example.com;}}'
    )
    children = tree[0].children[0].children
    assert children[0].arguments == ("$empty", "")
    assert children[1].arguments == ("$brace", "}")
    assert children[2].arguments == ("$semi", ";")
    assert server_projection(tree)[0]["serverNames"] == ["photo.example.com"]


@pytest.mark.parametrize(
    "text", ["http {", "server_name foo", "}", "a {b c}", 'a "unterminated;', "a \\"]
)
def test_invalid_grammar_is_not_treated_as_valid_mapping(text):
    with pytest.raises(ValueError):
        parse(text)


def test_include_cycle_and_dynamic_include_are_refused():
    with pytest.raises(ValueError, match="INCLUDE_CYCLE"):
        expand_includes(
            parse("include same.conf;"),
            "/main.conf",
            lambda *_: [("/main.conf", "http {}")],
        )
    with pytest.raises(ValueError, match="FIXED_INCLUDE"):
        expand_includes(
            parse("include $secret;"),
            "/main.conf",
            lambda *_: pytest.fail("must not load"),
        )


def test_nested_include_in_http_server_keeps_server_relationship():
    def include(_current, pattern):
        assert pattern == "listen.conf"
        return [("/listen.conf", "listen 443 ssl; server_name photo.example.com;")]

    result = server_projection(
        expand_includes(
            parse("http {server {include listen.conf;}}"), "/main.conf", include
        )
    )
    assert result[0]["listen"] == [["443", "ssl"]]
    assert result[0]["serverNames"] == ["photo.example.com"]


def test_config_read_limit_is_enforced_before_parsing():
    with pytest.raises(ValueError, match="BOUNDED_CONFIG"):
        parse(" " * (1024 * 1024 + 1))

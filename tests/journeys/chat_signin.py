"""An agent that is not signed in. With the stand-in agent (tests/fixtures/fake_agent.py; no model is called), whose
run ends the way Claude Code's does when it was never signed in ("Not logged in · Please run /login"):

- the error card says it in plain words, without the CLI's own /login command;
- the card has a Sign in button next to Retry, so the person signs in where the error is, not in a place that is not
  on screen."""
from _lib import make, open_project

DATA = "fresh"


def journey_not_signed_in(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.wait_until(lambda: ui.js("Store.chat.available && Store.chatReady"), 20, "the stand-in agent to be connected")
    pid = make(ui, "coupon", "Signin bracket", open=False)
    open_project(ui, pid)
    ui.click("composer")
    ui.type("notsignedin hello")
    ui.key("Return")
    ui.wait_until(lambda: any(e.get("t") == "error" for e in ui.js("Store.chatItems") or []), 40, "the error card")
    err = next(e for e in ui.js("Store.chatItems") if e.get("t") == "error")
    ui.eq(err.get("kind"), "signin", "a sign-in failure")
    ui.check("/login" not in (err.get("text", "") + err.get("hint", "")), "no command of the CLI's own interactive mode")
    # the card arrives a moment after its item is in Store.chatItems (the row is made and fades in): on a Linux runner
    # the words were read the same instant and were not there yet, though on screen when the failure was drawn (12-04)
    ui.wait_until(lambda: ui.sees("is not signed in"), 8, "the card to say it in plain words")
    btn = ui.item("chatSignin")
    ui.eq(btn.property("text"), "Sign in", "Sign in on the card itself")
    ui.check(btn.property("visible"), "Sign in shows")
    ui.item("chatRetry")
    ui.settle(600)
    ui.shot("chat-signin")

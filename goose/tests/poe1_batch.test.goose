import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import dictionary;
import os;
import main from "..";
import formats from "../formats";
import game from "../game";
import gems from "../gems";
import storage from "../storage";
import release from "../release";
import source from "../source";
import testing;
import .poe1_batch_helpers;

// Offline parity oracle from the Python release jobs for the pinned PoE 1 client.
// This includes ordering, primary and alternate titles, and every byte of wikitext.
fn poe1_batch_masteries_and_incursion(t: Test&) { check_poe1_batch(t); }

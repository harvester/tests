*** Settings ***
Documentation    Reset the target created by this run after all Robot workers exit.
Resource         ../keywords/backup.resource

*** Tasks ***
Clean up backup target
    Reset backup target after run

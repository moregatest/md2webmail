#!/usr/bin/env swift
import AppKit
import Foundation

guard CommandLine.arguments.count == 3 else {
    fputs("usage: clipboard.swift HTML_FILE TEXT_FILE\n", stderr)
    exit(2)
}

do {
    let htmlURL = URL(fileURLWithPath: CommandLine.arguments[1])
    let textURL = URL(fileURLWithPath: CommandLine.arguments[2])
    let htmlData = try Data(contentsOf: htmlURL)
    let plainText = try String(contentsOf: textURL, encoding: .utf8)

    let item = NSPasteboardItem()
    guard item.setData(htmlData, forType: .html) else {
        fputs("cannot set public.html\n", stderr)
        exit(3)
    }
    guard item.setString(plainText, forType: .string) else {
        fputs("cannot set plain text fallback\n", stderr)
        exit(4)
    }

    let board = NSPasteboard.general
    board.clearContents()
    guard board.writeObjects([item]) else {
        fputs("cannot write general pasteboard\n", stderr)
        exit(5)
    }

    for type in board.types ?? [] {
        print(type.rawValue)
    }
} catch {
    fputs("\(error)\n", stderr)
    exit(6)
}

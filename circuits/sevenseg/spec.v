// Hex seven-segment decoder.  d = {d3, d2, d1, d0} is the digit 0-F; a segment output is 1 when lit.
// Segments: a top, b upper right, c lower right, d bottom, e lower left, f upper left, g middle.
// Glyphs 0 1 2 3 4 5 6 7 8 9 A b C d E F (6 with its top bar, 7 = a b c, 9 with its bottom bar).
module sevenseg(input d0, input d1, input d2, input d3,
                output a, output b, output c, output d, output e, output f, output g);
  wire [3:0] v = {d3, d2, d1, d0};
  // {a, b, c, d, e, f, g}
  assign {a, b, c, d, e, f, g} =
    v == 4'h0 ? 7'b1111110 :  // 0
    v == 4'h1 ? 7'b0110000 :  // 1
    v == 4'h2 ? 7'b1101101 :  // 2
    v == 4'h3 ? 7'b1111001 :  // 3
    v == 4'h4 ? 7'b0110011 :  // 4
    v == 4'h5 ? 7'b1011011 :  // 5
    v == 4'h6 ? 7'b1011111 :  // 6
    v == 4'h7 ? 7'b1110000 :  // 7
    v == 4'h8 ? 7'b1111111 :  // 8
    v == 4'h9 ? 7'b1111011 :  // 9
    v == 4'hA ? 7'b1110111 :  // A
    v == 4'hB ? 7'b0011111 :  // b
    v == 4'hC ? 7'b1001110 :  // C
    v == 4'hD ? 7'b0111101 :  // d
    v == 4'hE ? 7'b1001111 :  // E
                7'b1000111;   // F
endmodule

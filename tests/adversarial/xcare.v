// y is x when a = 0: a proof must not treat that as a don't-care
module xs(input a, output y);
  assign y = a ? 1'b0 : 1'bx;
endmodule
